#!/usr/bin/env python3
"""Why B4 warns at 9.0 s in forest case F, and what the declared route gives away.

Read-only diagnosis of two known issues; see docs/METHOD_COMPARISON.md.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'ros2_ws/src/hri_reasoning'))
from hri_reasoning.core import RouteGraph                                        # noqa: E402
from hri_reasoning.tom import STATES, RouteToM, action_distribution, public_map, route  # noqa: E402

TRAIL_D_EDGES, TRAIL_D_NODES = ('trail_d', 'trail_d_east', 'exit_d'), ('trail_d', 'd_end')

if __name__ == '__main__':
    config = json.loads((ROOT / 'ros2_ws/src/hri_sim/config/forest_scenarios/F.json').read_text())
    four, multiplier = public_map(config), config['hazard_multiplier']
    three = {**four, 'edges': [e for e in four['edges'] if e['id'] not in TRAIL_D_EDGES],
             'nodes': {k: v for k, v in four['nodes'].items() if k not in TRAIL_D_NODES}}
    for label, public in (('four routes (current map)', four), ('without Trail D', three)):
        tom = RouteToM(public, 1.2, .03, hazard_multiplier=multiplier)
        tom.advance(0.)

        def belief():
            p = tom.filters['trail_a'].p
            return f"P(believes A open) {p[0] + p[2]:.3f}, informative actions {tom.informative_actions['trail_a']}"
        print(label)
        print('  prior             ', belief())
        likelihood = {s: action_distribution(tom.graph, 'start', four['goal'], {} if s == 'open_safe' else {'trail_a': s},
                                             1.2, .03, hazard_multiplier=multiplier)['fork'] for s in STATES}
        print('  P(Start to Fork | belief about A):', {s: round(p, 5) for s, p in likelihood.items()})
        tom.advance(5.)
        tom.action('start', 'fork', 5.)
        print('  after Start to Fork', belief())
        tom.advance(11.)
        tom.action('fork', 'trail_a', 11.)
        print('  after Fork to A    ', belief())
    graph = RouteGraph(four)
    for who, knowledge in (('unaware crew (F)', {}), ('aware crew (E)', {'trail_a': 'blocked'})):
        path, _ = route(graph, 'fork', four['goal'], knowledge, excluded=('start',), hazard_multiplier=multiplier)
        print(f'declared route, {who}:', ' > '.join(['start'] + path))
