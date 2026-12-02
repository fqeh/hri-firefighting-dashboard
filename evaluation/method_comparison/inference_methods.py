#!/usr/bin/env python3
"""HMM + theory of mind against simpler belief estimators, on simulated crews of forest case F.

The crews are drawn from the same choice model the estimator assumes (beta 1.2,
lapse .03) and from four mismatched ones. No human data.
"""
import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'ros2_ws/src/hri_reasoning'))
from hri_reasoning.core import RouteGraph                                        # noqa: E402
from hri_reasoning.tom import (DEFAULT_PRIOR, DEFAULT_TRANSITION, WAIT, RouteToM,  # noqa: E402
                               action_distribution, public_map)

STATIC = tuple(tuple(float(i == j) for j in range(4)) for i in range(4))
CREWS = ((1.2, .03), (.6, .03), (.3, .03), (.15, .03), (1.2, .15))


class Study:
    def __init__(self):
        config = json.loads((ROOT / 'ros2_ws/src/hri_sim/config/forest_scenarios/F.json').read_text())
        self.map, self.multiplier = public_map(config), config.get('hazard_multiplier', 4.)
        self.graph, self.goal, self.cache = RouteGraph(self.map), self.map['goal'], {}
        self.length = {(a, n): e.length for a in self.graph.nodes for n, e in self.graph.adjacency[a]}

    def crew(self, aware, beta, lapse, rng):
        """Moves from Start up to the choice at Fork (or until the crew leaves by another trail)."""
        knowledge, node, moves = {'trail_a': 'blocked'} if aware else {}, 'start', []
        for _ in range(12):
            options = action_distribution(self.graph, node, self.goal, knowledge, beta, lapse, hazard_multiplier=self.multiplier)
            x, action = rng.random(), None
            for action, p in options.items():
                x -= p
                if x <= 0:
                    break
            moves.append((node, action))
            if node == 'fork' and action != WAIT:
                break
            node = node if action == WAIT else action
            if node not in ('start', 'fork'):
                break
        return moves

    def posterior(self, moves, dynamics):
        """P(the crew believes Trail A is open); the tree blocks it."""
        key = tuple(moves), dynamics
        if key not in self.cache:
            model, now = RouteToM(self.map, 1.2, .03, DEFAULT_PRIOR, DEFAULT_TRANSITION if dynamics else STATIC,
                                  hazard_multiplier=self.multiplier), 0.
            model.advance(0.)
            for origin, target in moves:
                model.advance(now)
                model.action(origin, target, now)
                now += 2. if target == WAIT else self.length[origin, target]
            p = model.filters['trail_a'].p
            self.cache[key] = p[0] + p[2]
        return self.cache[key]


def heading(moves):
    last = moves[-1] if moves else None
    if last == ('fork', 'trail_a'):
        return .9
    return .1 if last and last[0] == 'fork' and last[1] != WAIT else .5


def score(rows):
    unaware, aware = [p for p, y in rows if y], [p for p, y in rows if not y]
    return dict(accuracy=sum((p >= .5) == bool(y) for p, y in rows) / len(rows),
                brier=sum((p - y) ** 2 for p, y in rows) / len(rows),
                missed_unaware=sum(p < .5 for p in unaware) / len(unaware),
                false_alarms_on_aware=sum(p >= .5 for p in aware) / len(aware))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--crews', type=int, default=1500, help='aware and unaware crews, each')
    parser.add_argument('--output', type=Path, default=ROOT / 'results/method_comparison/inference_methods.json')
    args = parser.parse_args()
    study, report = Study(), []
    for beta, lapse in CREWS:
        rng = random.Random(7)
        crews = [(study.crew(aware, beta, lapse, rng), 1 - aware) for _ in range(args.crews) for aware in (0, 1)]
        for stage in ('before fork', 'after fork'):
            rows = {'HMM + ToM': [], 'ToM without dynamics': [], 'Heading rule': [], 'Prior only': []}
            for moves, truth in crews:
                seen = moves if stage == 'after fork' else [m for m in moves if m[0] != 'fork' or m[1] == WAIT]
                for name, p in (('HMM + ToM', study.posterior(seen, True)), ('ToM without dynamics', study.posterior(seen, False)),
                                ('Heading rule', heading(seen)), ('Prior only', DEFAULT_PRIOR[0] + DEFAULT_PRIOR[2])):
                    rows[name].append((p, truth))
            report.append(dict(beta=beta, lapse=lapse, stage=stage, methods={n: score(r) for n, r in rows.items()}))
            print(f'crew beta {beta}, lapse {lapse}, {stage}')
            for name, r in report[-1]['methods'].items():
                print(f"  {name:22s} accuracy {r['accuracy']:.3f}  Brier {r['brier']:.3f}  missed unaware {r['missed_unaware']:.3f}  "
                      f"false alarms on aware {r['false_alarms_on_aware']:.3f}")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1) + '\n')
