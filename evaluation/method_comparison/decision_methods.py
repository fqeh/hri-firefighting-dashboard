#!/usr/bin/env python3
"""Exact score of every warning-decision method in the project's own warning MDP.

This is an analysis of the abstract model, not a Gazebo result. Value iteration
optimises the same loss that scores it, so it wins by construction; the useful
output is how far the other methods are from it.
"""
import argparse
import copy
import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REASONING = ROOT / 'ros2_ws/src/hri_reasoning'
sys.path.insert(0, str(REASONING))
from hri_reasoning.warning_model import ACTIONS, WarningMDP, expected_losses    # noqa: E402

WARN, SILENT = 'EXPLICIT_WARNING', 'SILENT'
OPTIMAL, LIVE, Q = 'Value iteration', 'Expected loss (live default)', 'Q-learning'
SENSITIVITY = {'missed danger x0.25': {'missed_danger': .25}, 'missed danger x4': {'missed_danger': 4},
               'false alarm x4': {'unnecessary_alert': 4}, 'false alarm x10': {'unnecessary_alert': 10},
               'interruption x5': {'explicit_interruption': 5},
               'exposure and missed danger x0.1': {'hazard_exposure': .1, 'missed_danger': .1}}


def policy_value(mdp, policy, tolerance=1e-9):
    states = range(len(mdp.states))
    value = [0.] * len(states)
    while True:
        new = [mdp.cost(s, policy[s]) + mdp.discount * sum(p * value[n] for n, p in mdp.transitions(s, policy[s]).items())
               for s in states]
        if max(abs(a - b) for a, b in zip(value, new)) < tolerance:
            return new
        value = new


def policy_iteration(mdp):
    states = range(len(mdp.states))
    policy, rounds = {s: SILENT for s in states}, 0
    while rounds < 50:
        rounds += 1
        value = policy_value(mdp, policy)
        new = {s: min(ACTIONS, key=lambda a: mdp.cost(s, a) + mdp.discount *
                      sum(p * value[n] for n, p in mdp.transitions(s, a).items())) for s in states}
        if new == policy:
            return policy, rounds
        policy = new
    raise RuntimeError('policy iteration did not converge')


def live_policy(mdp):
    def choose(s):
        if s == mdp.terminal:
            return SILENT
        losses = expected_losses(mdp.context(s), mdp.config, True)
        return min(losses, key=losses.get)
    return {s: choose(s) for s in range(len(mdp.states))}


def rule(mdp, condition):
    """condition(urgency, memory) -> warn; memory is 0 new, 1 pending, 2 acknowledged."""
    return {s: WARN if s != mdp.terminal and condition(mdp.states[s][2], mdp.states[s][3]) else SILENT
            for s in range(len(mdp.states))}


def compare(config, seeds, episodes, with_policy_iteration=True):
    mdp = WarningMDP(config)
    starts = [s for s in range(mdp.terminal) if mdp.states[s][3] == 0]          # hazards not yet warned about
    settings = dict(steps=30, alpha=.15, epsilon=.25)
    policies = {OPTIMAL: [mdp.value_iteration()['policy']], LIVE: [live_policy(mdp)],
                'B1 never warn': [rule(mdp, lambda u, m: False)],
                'B2 warn when near': [rule(mdp, lambda u, m: (u == 2 and m != 2) or (u >= 1 and m == 0))],
                'B3 warn for every hazard': [rule(mdp, lambda u, m: m == 0 or (u == 2 and m != 2))],
                Q: [mdp.train_q(seed=k, episodes=episodes, **settings)['policy'] for k in seeds]}
    if with_policy_iteration:
        policies['Policy iteration'] = [policy_iteration(mdp)[0]]
    best, result = policies[OPTIMAL][0], {}
    for name, runs in policies.items():
        losses = [sum(v[s] for s in starts) / len(starts) for v in (policy_value(mdp, p) for p in runs)]
        result[name] = dict(loss=statistics.mean(losses), losses=losses,
                            same_action=statistics.mean(sum(p[s] == best[s] for s in starts) / len(starts) for p in runs))
    for row in result.values():
        row['above_optimal'] = row['loss'] / result[OPTIMAL]['loss'] - 1
    return dict(sorted(result.items(), key=lambda x: x[1]['loss']))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--episodes', type=int, default=18000)
    parser.add_argument('--seeds', type=int, nargs='+', default=[0, 1, 2])
    parser.add_argument('--output', type=Path, default=ROOT / 'results/method_comparison/decision_methods.json')
    args = parser.parse_args()
    base = json.loads((REASONING / 'config/warning_policy.json').read_text())
    report = {'default costs': compare(base, args.seeds, args.episodes)}
    for label, changes in SENSITIVITY.items():
        config = copy.deepcopy(base)
        for key, factor in changes.items():
            config['costs'][key] *= factor
        report[label] = compare(config, args.seeds[:1], args.episodes, False)
    for label, rows in report.items():
        print(label)
        for name, row in rows.items():
            print(f"  {name:30s} loss {row['loss']:8.2f}  above optimal {100 * row['above_optimal']:7.1f}%  "
                  f"same action {100 * row['same_action']:5.1f}%")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1) + '\n')
