"""Evacuation-route MDP on a real road or trail graph.

State: the junction where the crew stands. Action: the edge to take next.
Inside a hazard an edge can be cut off (lose DELAY_MIN and stay) and poor
visibility can send the crew down another edge. The hazard model and every
constant below are assumptions; only the map and fire perimeters are data.
"""
import heapq
import math
import random
from collections import defaultdict

import numpy as np

SPEED = 1.4            # walking speed, m/s
EXPOSURE_WEIGHT = 5.   # cost of one minute inside the hazard, in minutes
DELAY_MIN = 5.         # minutes lost when an edge is found cut off
CUT_LENGTH = 400.      # metres of hazard at which P(cut off) reaches 1 - 1/e
MAX_CUT = .9           # cap on P(cut off); 1 would make the edge impossible
WRONG_TURN = .25       # P(wrong turn) on an edge fully inside the hazard
END_PENALTY = 200.     # cost of finishing at an exit or assembly point in the hazard

# Q-learning rate after n visits. 'decay-to-zero' was the first attempt: it decays before values
# cross the map, so the crew loops far from the goals. Kept to reproduce that failure.
LEARNING_RATES = {'floor-0.1': lambda n: max(.1, 1 / (1 + .05 * n)), 'constant-0.15': lambda n: .15,
                  'decay-to-zero': lambda n: 1 / (1 + .05 * n)}


# ---------------------------------------------------------------- geometry

def project(elements):
    """Node id -> metres on a local plane, plus the same projection as a function."""
    nodes = {e['id']: (e['lat'], e['lon']) for e in elements if e['type'] == 'node'}
    lat0 = sum(p[0] for p in nodes.values()) / len(nodes)
    lon0 = sum(p[1] for p in nodes.values()) / len(nodes)
    k = 111320 * math.cos(math.radians(lat0))

    def to_xy(lat, lon):
        return (lon - lon0) * k, (lat - lat0) * 110540
    return {i: to_xy(*p) for i, p in nodes.items()}, to_xy


def samples(points, step=20):
    """Points every `step` metres along a polyline."""
    out = []
    for p, q in zip(points, points[1:]):
        n = max(1, int(math.dist(p, q) / step))
        out += [(p[0] + (q[0] - p[0]) * (i + .5) / n, p[1] + (q[1] - p[1]) * (i + .5) / n) for i in range(n)]
    return out


def inside_ring(points, ring):
    x, y = (np.array([p[i] for p in points]) for i in (0, 1))
    inside, ring = np.zeros(len(points), bool), np.array(ring)
    for (ax, ay), (bx, by) in zip(ring[:-1], ring[1:]):
        if ay != by:
            inside ^= ((ay > y) != (by > y)) & (x < (bx - ax) * (y - ay) / (by - ay) + ax)
    return inside


# ------------------------------------------------------------------- graph

def build_graph(xy, ways, extra=()):
    """Largest connected part, {node: {neighbour: (metres, polyline)}}."""
    uses = defaultdict(int)
    for way in ways:
        for i, n in enumerate(way['nodes']):
            uses[n] += 1 + (i in (0, len(way['nodes']) - 1))
    junctions = {n for n, c in uses.items() if c > 1} | set(extra)
    adj = defaultdict(dict)
    for way in ways:
        segment = [way['nodes'][0]]
        for n in way['nodes'][1:]:
            segment.append(n)
            if n in junctions or n == way['nodes'][-1]:
                a, b = segment[0], segment[-1]
                length = sum(math.dist(xy[p], xy[q]) for p, q in zip(segment, segment[1:]))
                if a != b and (b not in adj[a] or adj[a][b][0] > length):
                    adj[a][b] = adj[b][a] = (length, [xy[i] for i in segment])
                segment = [n]
    part = set(max(components(adj), key=len))
    return {u: dict(adj[u]) for u in part}


def components(adj):
    found, seen = [], set()
    for start in list(adj):
        if start in seen:
            continue
        queue = [start]
        seen.add(start)
        for u in queue:
            for v in adj[u]:
                if v not in seen:
                    seen.add(v)
                    queue.append(v)
        found.append(queue)
    return found


def contract(adj, goals, xy):
    """Merge pass-through points, so that a state is a real route decision."""
    adj, keep, changed = {u: dict(v) for u, v in adj.items()}, set(goals), True
    while changed:
        changed = False
        for u in list(adj):
            if u in keep or len(adj[u]) != 2:
                continue
            (a, (len_a, path_a)), (b, (len_b, path_b)) = adj[u].items()
            if a == b or b in adj[a]:
                continue

            def ending_at(path, end):
                return path if math.dist(path[-1], end) < 1e-6 else path[::-1]
            path = ending_at(path_a, xy[u]) + ending_at(path_b, xy[u])[::-1]
            adj[a][b] = adj[b][a] = (len_a + len_b, path)
            del adj[a][u], adj[b][u], adj[u]
            changed = True
    return adj


def edge_samples(adj):
    points = {}
    for u in adj:
        for v, (_, path) in adj[u].items():
            points.setdefault(frozenset((u, v)), samples(path))
    return points


# --------------------------------------------------------------------- MDP

class RouteMDP:
    def __init__(self, adj, goals, hazard, xy):
        """hazard: {frozenset(edge): fraction of its length inside the hazard}."""
        self.nodes = list(adj)
        index = {n: i for i, n in enumerate(self.nodes)}
        self.n = len(self.nodes)
        self.goals = {index[g] for g in goals}
        self.end_cost = {index[g]: END_PENALTY if any(hazard[frozenset((g, v))] > .5 for v in adj[g]) else 0.
                         for g in goals}
        self.edges, self.actions = [], []
        for n in self.nodes:
            row = []
            for v, (length, _) in adj[n].items():
                f, minutes = hazard[frozenset((n, v))], length / SPEED / 60
                row.append((index[v], minutes, min(MAX_CUT, 1 - math.exp(-f * length / CUT_LENGTH)), f * minutes, f))
            self.edges.append(row)
        for row in self.edges:
            actions = []
            for k, edge in enumerate(row):
                slip = WRONG_TURN * edge[4] if len(row) > 1 else 0.
                weights = [(1 - slip) if j == k else slip / (len(row) - 1) for j in range(len(row))]
                # outcome: (probability, next node, cost, minutes, hazard minutes); node -1 = cut off, stay
                outcomes = [(w * (1 - e[2]), e[0], e[1] + EXPOSURE_WEIGHT * e[3], e[1], e[3])
                            for w, e in zip(weights, row) if w > 0]
                outcomes.append((sum(w * e[2] for w, e in zip(weights, row)), -1, DELAY_MIN, DELAY_MIN, 0.))
                actions.append(outcomes)
            self.actions.append(actions)
        self.free = [i for i in range(self.n) if i not in self.goals]
        self.straight = [min(math.dist(xy[n], xy[g]) for g in goals) / SPEED / 60 for n in self.nodes]

    def backup(self, outcomes, value):
        """Expected cost of an action, with the 'cut off, stay' loop solved in closed form."""
        stay = outcomes[-1][0]
        return (sum(p * (c + value[j]) for p, j, c, _, _ in outcomes[:-1]) + stay * DELAY_MIN) / (1 - stay)

    def value_iteration(self, tolerance=1e-7, limit=50000):
        value = [self.end_cost.get(i, self.straight[i]) for i in range(self.n)]
        sweeps = 0
        while sweeps < limit:
            sweeps += 1
            change = 0.
            for i in self.free:
                best = min(self.backup(a, value) for a in self.actions[i])
                change, value[i] = max(change, abs(best - value[i])), best
            if change < tolerance:
                break
        policy = [None if i in self.goals else
                  min(range(len(self.actions[i])), key=lambda k: self.backup(self.actions[i][k], value))
                  for i in range(self.n)]
        return value, policy, sweeps

    def shortest_path(self, aware):
        """Dijkstra to the nearest goal; `aware` adds exposure, delay and end penalties to the edge costs."""
        reverse = defaultdict(list)
        for i in self.free:
            for k, e in enumerate(self.edges[i]):
                extra = EXPOSURE_WEIGHT * e[3] + e[2] / (1 - e[2]) * DELAY_MIN if aware else 0
                reverse[e[0]].append((i, k, e[1] + extra))
        distance, policy, heap = [math.inf] * self.n, [None] * self.n, []
        for g in self.goals:
            distance[g] = self.end_cost[g] if aware else 0.
            heap.append((distance[g], g))
        heapq.heapify(heap)
        while heap:
            d, v = heapq.heappop(heap)
            if d > distance[v]:
                continue
            for i, k, c in reverse[v]:
                if d + c < distance[i]:
                    distance[i], policy[i] = d + c, k
                    heapq.heappush(heap, (d + c, i))
        return policy

    def q_learning(self, episodes, seed, steps=600, rate='floor-0.1'):
        """Tabular Q-learning; samples outcomes from this model and never reads its probabilities."""
        rng, rate = random.Random(seed), LEARNING_RATES[rate]
        q = [[self.edges[i][k][1] + self.straight[self.edges[i][k][0]] for k in range(len(a))]
             for i, a in enumerate(self.actions)]
        visits = [[0] * len(a) for a in self.actions]
        for episode in range(episodes):
            i = rng.choice(self.free)
            epsilon = max(.05, .4 * (1 - episode / episodes))
            for _ in range(steps):
                k = rng.randrange(len(q[i])) if rng.random() < epsilon else min(range(len(q[i])), key=q[i].__getitem__)
                u = rng.random()
                for p, j, c, _, _ in self.actions[i][k]:
                    u -= p
                    if u < 0:
                        break
                if j == -1:
                    j = i
                visits[i][k] += 1
                future = self.end_cost[j] if j in self.goals else min(q[j])
                q[i][k] += rate(visits[i][k]) * (c + future - q[i][k])
                i = j
                if i in self.goals:
                    break
        return [None if i in self.goals else min(range(len(q[i])), key=q[i].__getitem__) for i in range(self.n)]

    def evaluate(self, policy):
        """Exact expected (cost, minutes, hazard minutes, P(end in hazard)) per start, and the likeliest goal.

        A start is NaN when the policy can trap the crew in a loop from it: it does not always arrive.
        """
        successors = {i: [j for p, j, *_ in self.actions[i][policy[i]][:-1] if p > 0] for i in self.free}
        reverse = defaultdict(list)
        for i in self.free:
            for j in successors[i]:
                reverse[j].append(i)
        reach, queue = set(self.goals), list(self.goals)
        for u in queue:
            for v in reverse[u]:
                if v not in reach:
                    reach.add(v)
                    queue.append(v)
        trapped = set(self.free) - reach
        queue = list(trapped)
        for u in queue:
            for v in reverse[u]:
                if v not in trapped and v not in self.goals:
                    trapped.add(v)
                    queue.append(v)
        good, goals = [i for i in self.free if i not in trapped], sorted(self.goals)
        row_of, goal_of = {i: r for r, i in enumerate(good)}, {g: r for r, g in enumerate(goals)}
        a, b, arrive = np.eye(len(good)), np.zeros((len(good), 4)), np.zeros((len(good), len(goals)))
        for i in good:
            r, outcomes = row_of[i], self.actions[i][policy[i]]
            stay, go = outcomes[-1][0], 1 - outcomes[-1][0]
            b[r] += np.array([stay * DELAY_MIN / go, stay * DELAY_MIN / go, 0, 0])
            for p, j, c, minutes, exposure in outcomes[:-1]:
                b[r] += p / go * np.array([c, minutes, exposure, 0])
                if j in self.goals:
                    b[r] += p / go * np.array([self.end_cost[j], 0, 0, self.end_cost[j] > 0])
                    arrive[r, goal_of[j]] += p / go
                else:
                    a[r, row_of[j]] -= p / go
        solution = np.linalg.solve(a, np.hstack([b, arrive]))
        result, destination = np.full((self.n, 4), np.nan), np.full(self.n, -1)
        for i in good:
            result[i] = solution[row_of[i], :4]
            destination[i] = goals[int(np.argmax(solution[row_of[i], 4:]))]
        return result, destination
