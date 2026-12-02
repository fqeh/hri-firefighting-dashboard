import math
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'evaluation/dataset_pilot'))
try:
    import numpy as np
    from model import RouteMDP, build_graph, contract, inside_ring
except ImportError:                               # the dashboard-only host may lack numpy
    np = None

# 0 is a junction with a short way to goal 3 (through 1) and a long way to goal 4 (through 2).
XY = {0: (0., 0.), 1: (100., 0.), 2: (0., 200.), 3: (200., 0.), 4: (0., 400.)}
WAYS = [{'nodes': [0, 1, 3]}, {'nodes': [0, 2, 4]}]


@unittest.skipIf(np is None, 'numpy is not installed')
class DatasetPilotTests(unittest.TestCase):
    def mdp(self, hazardous=()):
        adj = build_graph(XY, WAYS, extra=(1, 2))
        hazard = {frozenset((u, v)): float(frozenset((u, v)) in hazardous) for u in adj for v in adj[u]}
        return RouteMDP(adj, [3, 4], hazard, XY)

    def test_without_hazard_value_iteration_is_the_shortest_path(self):
        mdp = self.mdp()
        value, policy, _ = mdp.value_iteration()
        self.assertEqual(policy, mdp.shortest_path(False))
        self.assertAlmostEqual(value[mdp.nodes.index(0)], 200 / 1.4 / 60, 6)

    def test_value_iteration_matches_its_exact_evaluation_and_avoids_the_hazard(self):
        mdp = self.mdp({frozenset((0, 1)), frozenset((1, 3))})
        start = mdp.nodes.index(0)
        value, policy, _ = mdp.value_iteration()
        result, destination = mdp.evaluate(policy)
        for i in mdp.free:
            self.assertAlmostEqual(result[i, 0], value[i], 4)
        self.assertEqual(mdp.nodes[destination[start]], 4)                          # longer, but out of the hazard
        near, near_goal = mdp.evaluate(mdp.shortest_path(False))
        self.assertEqual(mdp.nodes[near_goal[start]], 3)
        self.assertGreater(near[start, 0], result[start, 0])
        self.assertEqual(result[start, 3], 0.)

    def test_a_policy_that_loops_does_not_arrive(self):
        mdp = self.mdp()
        _, policy, _ = mdp.value_iteration()
        zero, one = mdp.nodes.index(0), mdp.nodes.index(1)
        policy[zero] = next(k for k, e in enumerate(mdp.edges[zero]) if e[0] == one)
        policy[one] = next(k for k, e in enumerate(mdp.edges[one]) if e[0] == zero)
        result, _ = mdp.evaluate(policy)
        self.assertTrue(math.isnan(result[zero, 0]) and math.isnan(result[one, 0]))
        self.assertFalse(math.isnan(result[mdp.nodes.index(2), 0]))

    def test_q_learning_finds_the_same_policy_on_a_small_map(self):
        mdp = self.mdp({frozenset((0, 1)), frozenset((1, 3))})
        self.assertEqual(mdp.q_learning(3000, 1), mdp.value_iteration()[1])

    def test_contract_merges_pass_through_points_and_keeps_the_length(self):
        adj = contract(build_graph(XY, WAYS, extra=(1, 2)), [3, 4], XY)
        self.assertEqual(set(adj), {3, 4})                                           # 0, 1 and 2 only pass through
        self.assertAlmostEqual(adj[3][4][0], 600.)
        self.assertEqual(sorted((adj[3][4][1][0], adj[3][4][1][-1])), sorted((XY[3], XY[4])))

    def test_point_in_polygon(self):
        ring = [(0, 0), (10, 0), (10, 10), (0, 10), (0, 0)]
        self.assertEqual(inside_ring([(5, 5), (15, 5), (-1, 5)], ring).tolist(), [True, False, False])


if __name__ == '__main__':
    unittest.main()
