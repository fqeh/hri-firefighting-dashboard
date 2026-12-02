#!/usr/bin/env python3
"""Value iteration, Q-learning and shortest-path baselines on OpenStreetMap extracts.

Run fetch_data.py first. Use `python3 -I` (the maps are downloaded, untrusted input).
"""
import argparse
import json
import math
import os
import random
import sys
import time
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

os.environ.setdefault('OPENBLAS_NUM_THREADS', '1')
os.environ.setdefault('OMP_NUM_THREADS', '1')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np                                                             # noqa: E402
from model import (EXPOSURE_WEIGHT, END_PENALTY, LEARNING_RATES, RouteMDP, build_graph, components, contract,  # noqa: E402
                   edge_samples, inside_ring, project)

ROOT = Path(__file__).resolve().parents[2]
TRAILS = ('path', 'track')
ROADS = ('residential', 'tertiary', 'secondary', 'primary', 'unclassified')
PLANT_BOX = (51.776, 4.612, 51.802, 4.662)        # south, west, north, east
NEAREST, AWARE, VI = 'nearest goal, hazard ignored', 'hazard-aware shortest path', 'value iteration'


def load(path, keep):
    elements = json.loads(path.read_text())['elements']
    xy, to_xy = project(elements)
    ways = [e for e in elements if e['type'] == 'way']
    return xy, [w for w in ways if keep(w['tags'].get('highway'))], ways, to_xy


def crop_with_most_exits(full, exits, xy, half=4000):
    """The 8 km box, centred between two exits, whose largest part has most exits."""
    best = None
    for g in exits:
        for h in exits:
            cx, cy = (xy[g][0] + xy[h][0]) / 2, (xy[g][1] + xy[h][1]) / 2
            ok = {n for n in full if abs(xy[n][0] - cx) < half and abs(xy[n][1] - cy) < half}
            for part in components({u: {v: e for v, e in full[u].items() if v in ok} for u in ok}):
                key = (sum(n in set(exits) for n in part), len(part))
                if best is None or key > best[0]:
                    best = (key, set(part))
    return {u: {v: e for v, e in full[u].items() if v in best[1]} for u in best[1]}


def forest(data, crop):
    """Exits are trail junctions on a public road; hazards are recorded fire perimeters."""
    xy, trails, ways, to_xy = load(data / 'forest_roads.json', lambda h: h in TRAILS)
    road = {n for w in ways if w['tags'].get('highway') in ROADS for n in w['nodes']}
    adj = build_graph(xy, trails, road & {n for w in trails for n in w['nodes']})
    if crop:
        adj = crop_with_most_exits(adj, [n for n in adj if n in road], xy)
    goals = [n for n in adj if n in road]
    adj = contract(adj, goals, xy)
    flat = [(e, p) for e, points in edge_samples(adj).items() for p in points]
    fires = []
    for feature in json.loads((data / 'fire_perimeters.json').read_text())['features']:
        geometry = feature['geometry']
        if not geometry:
            continue
        inside = np.zeros(len(flat), bool)
        for polygon in ([geometry['coordinates']] if geometry['type'] == 'Polygon' else geometry['coordinates']):
            for ring in polygon:
                inside ^= inside_ring([p for _, p in flat], [to_xy(q[1], q[0]) for q in ring])
        # Keep fires over 10-60% of the trails; the same fire is often listed several times.
        if not .1 < inside.mean() < .6 or any((inside ^ other).mean() < .05 for *_, other in fires):
            continue
        per_edge = defaultdict(list)
        for (edge, _), hit in zip(flat, inside):
            per_edge[edge].append(hit)
        name = f"{feature['properties']['INCIDENT']} {feature['properties']['FIRE_YEAR_INT']}"
        fires.append((name, {e: float(np.mean(v)) for e, v in per_edge.items()}, inside))
    return [(f'{n} ({100 * i.mean():.0f}% of trails)', RouteMDP(adj, goals, h, xy)) for n, h, i in fires], adj


def plant(data, crop, plumes=12, seed=7):
    """Goals are mapped assembly points; hazards are simulated gas plumes near them."""
    keep = ((lambda h: h in ROADS + ('service',)) if crop else
            (lambda h: h not in ('motorway', 'motorway_link', 'trunk', 'trunk_link', 'construction', 'proposed')))
    xy, ways, _, to_xy = load(data / 'plant_roads.json', keep)
    points = [(e.get('lat') or e['center']['lat'], e.get('lon') or e['center']['lon'])
              for e in json.loads((data / 'assembly_points.json').read_text())['elements']]
    points = [to_xy(*p) for p in points
              if PLANT_BOX[0] < p[0] < PLANT_BOX[2] and PLANT_BOX[1] < p[1] < PLANT_BOX[3]]
    centre, half = [sum(p[i] for p in points) / len(points) for i in (0, 1)], 700 if crop else 1100
    adj = build_graph(xy, [w for w in ways if all(abs(xy[n][i] - centre[i]) < half for n in w['nodes'] for i in (0, 1))])
    goals = []
    for p in points:
        d, n = min((math.dist(xy[n], p), n) for n in adj)
        if d < 120 and all(math.dist(xy[n], xy[g]) > 100 for g in goals):
            goals.append(n)
    adj = contract(adj, goals, xy)
    sampled = edge_samples(adj)
    rng, scenarios = random.Random(seed), []
    origins = sorted(n for n in adj if any(math.dist(xy[n], p) < 500 for p in points))
    for k in range(plumes):
        c, angle = xy[rng.choice(origins)], rng.random() * 2 * math.pi
        cx, cy = c[0] - 100 * math.cos(angle), c[1] - 100 * math.sin(angle)

        def inside(p):
            dx, dy = p[0] - cx, p[1] - cy
            along, across = dx * math.cos(angle) + dy * math.sin(angle), dy * math.cos(angle) - dx * math.sin(angle)
            return -60 < along < 800 and abs(across) < 60 + .25 * max(along, 0)
        hazard = {e: float(np.mean([inside(q) for q in pts])) for e, pts in sampled.items()}
        scenarios.append((f'plume {k + 1}', RouteMDP(adj, goals, hazard, xy)))
    return scenarios, adj


PILOTS = {'forest': (forest, False, (10000, 50000, 200000)), 'forest-crop': (forest, True, (10000, 50000, 200000)),
          'plant': (plant, False, (10000, 50000, 200000)), 'plant-crop': (plant, True, (10000, 50000, 200000))}


def summary(mdp, results, reference):
    """Means over the starts from which this policy always arrives, next to value iteration on the same starts."""
    good = [i for i in mdp.free if not np.isnan(results[i, 0])]
    cost, minutes, exposure, end = results[good].mean(0)
    return dict(cost=cost, minutes=minutes, hazard_minutes=exposure, ends_in_hazard=end,
                always_arrives=len(good) / len(mdp.free), cost_over_vi_same_starts=cost / reference[good, 0].mean())


def scenario(job):
    name, mdp, episodes, seeds, rate = job
    started = time.perf_counter()
    value, best, sweeps = mdp.value_iteration()
    seconds = {VI: time.perf_counter() - started}
    policies = {NEAREST: [mdp.shortest_path(False)], AWARE: [mdp.shortest_path(True)], VI: [best]}
    for e in episodes:
        started = time.perf_counter()
        policies[f'Q-learning, {e} episodes'] = [mdp.q_learning(e, s, rate=rate) for s in seeds]
        seconds[f'Q-learning, {e} episodes'] = (time.perf_counter() - started) / len(seeds)
    evaluated = {n: [mdp.evaluate(p) for p in ps] for n, ps in policies.items()}
    reference, goals_vi = evaluated[VI][0]
    assert max(abs(reference[i, 0] - value[i]) for i in mdp.free) < 1e-3, 'value iteration must match its evaluation'
    rows = {}
    for n, runs in evaluated.items():
        each = [summary(mdp, r, reference) for r, _ in runs]
        for row, policy in zip(each, policies[n]):
            row['same_action_as_vi'] = float(np.mean([policy[i] == best[i] for i in mdp.free]))
        rows[n] = each
    goals_near = evaluated[NEAREST][0][1]
    return dict(scenario=name, goals_in_hazard=sum(v > 0 for v in mdp.end_cost.values()), vi_sweeps=sweeps, seconds=seconds,
                best_goal_not_nearest=float(np.mean([goals_vi[i] != goals_near[i] for i in mdp.free])), methods=rows)


def run(name, data, seeds, workers, rate='floor-0.1'):
    build, crop, episodes = PILOTS[name]
    scenarios, adj = build(data, crop)
    first = scenarios[0][1]
    with Pool(workers) as pool:
        details = pool.map(scenario, [(n, m, episodes, seeds, rate) for n, m in scenarios], chunksize=1)
    table = {}
    for method in details[0]['methods']:
        per_seed = [{k: float(np.mean([d['methods'][method][s][k] for d in details])) for k in details[0]['methods'][method][0]}
                    for s in range(len(details[0]['methods'][method]))]
        table[method] = {k: float(np.mean([r[k] for r in per_seed])) for k in per_seed[0]}
        table[method]['always_arrives_by_seed'] = [r['always_arrives'] for r in per_seed]
    near, vi = table[NEAREST], table[VI]
    parts = dict(minutes=near['minutes'] - vi['minutes'],
                 hazard_exposure=EXPOSURE_WEIGHT * (near['hazard_minutes'] - vi['hazard_minutes']),
                 end_penalty=END_PENALTY * (near['ends_in_hazard'] - vi['ends_in_hazard']))
    changed = [d['best_goal_not_nearest'] for d in details]
    return dict(pilot=name, scenarios=len(details), junctions=first.n, edges=sum(map(len, first.edges)) // 2,
                goals=len(first.goals), network_km=sum(e[0] for u in adj for e in adj[u].values()) / 2000,
                q_seeds=list(seeds), q_rate=rate,
                methods=table, gain_over_nearest=dict(total=near['cost'] - vi['cost'], parts=parts),
                best_goal_not_nearest=dict(mean=float(np.mean(changed)), minimum=min(changed), maximum=max(changed)),
                details=details)


def show(r):
    print(f"\n{r['pilot']}: {r['scenarios']} scenarios, {r['junctions']} junctions, {r['edges']} edges, {r['goals']} goals, "
          f"{r['network_km']:.1f} km")
    for n, m in r['methods'].items():
        print(f"  {n:30s} cost {m['cost']:7.2f}  minutes {m['minutes']:6.2f}  "
              f"hazard {m['hazard_minutes']:6.3f}  "
              f"ends in hazard {100 * m['ends_in_hazard']:5.1f}%  always arrives {100 * m['always_arrives']:5.1f}% "
              f"{[round(100 * x, 1) for x in m['always_arrives_by_seed']]}  cost/VI same starts {m['cost_over_vi_same_starts']:.3f}  "
              f"same action {100 * m['same_action_as_vi']:.0f}%")
    g, b = r['gain_over_nearest'], r['best_goal_not_nearest']
    print(f"  VI gain over nearest {g['total']:.2f} = " + ' + '.join(f'{k} {v:.2f}' for k, v in g['parts'].items()))
    print(f"  best goal is not the nearest: {100 * b['mean']:.1f}% of starts "
          f"({100 * b['minimum']:.0f}-{100 * b['maximum']:.0f}%)", flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pilots', nargs='*', default=list(PILOTS), help=f'any of {", ".join(PILOTS)} (default: all)')
    parser.add_argument('--data', type=Path, default=ROOT / 'results/dataset_pilot/data')
    parser.add_argument('--output', type=Path, default=ROOT / 'results/dataset_pilot')
    parser.add_argument('--seeds', type=int, nargs='+', default=[1, 2, 3], help='Q-learning seeds')
    parser.add_argument('--workers', type=int, default=4)
    parser.add_argument('--rate', choices=list(LEARNING_RATES), default='floor-0.1', help='Q-learning rate schedule')
    args = parser.parse_args()
    for pilot in args.pilots:
        if pilot not in PILOTS:
            parser.error(f'unknown pilot {pilot}')
    args.output.mkdir(parents=True, exist_ok=True)
    for pilot in args.pilots:
        report = run(pilot, args.data, args.seeds, args.workers, args.rate)
        (args.output / f'{pilot}.json').write_text(json.dumps(report, indent=1) + '\n')
        show(report)
