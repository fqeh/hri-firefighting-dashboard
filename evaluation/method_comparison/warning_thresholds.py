#!/usr/bin/env python3
"""How the warning threshold moves with miss and false-alarm costs (contribution ii)."""
import argparse
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REASONING = ROOT / 'ros2_ws/src/hri_reasoning'
sys.path[:0] = [str(REASONING), str(Path(__file__).resolve().parent)]
from decision_methods import policy_value                                        # noqa: E402
from hri_reasoning.warning_model import WarningMDP                               # noqa: E402

ALERTS = ('SOFT_CUE', 'EXPLICIT_WARNING')
# Probability bins, episodes, learning rate. The first is the project's default training.
BUDGETS = ((5, 18000, .15), (5, 200000, .15), (5, 200000, .03), (41, 60000, .15), (41, 600000, .15), (41, 600000, .03))


def model(base, bins=5, **factors):
    config = copy.deepcopy(base)
    config['probability_bins'] = bins
    for key, factor in factors.items():
        config['costs'][key] *= factor
    return WarningMDP(config)


def regions(mdp, policy):
    """Actions along P(false belief): new hazard, severity 1.0, low urgency, low uncertainty."""
    found = []
    for b in range(mdp.bins):
        action = policy[mdp.index[(b, 1, 0, 0, 0)]]
        if not found or found[-1][0] != action:
            found.append((action, b / (mdp.bins - 1)))
    return found


def broken_slices(mdp, policy):
    """Slices that alert at some probability but not at a higher one, so no threshold exists."""
    broken = total = 0
    for severity in range(len(mdp.config['severity_bins'])):
        for urgency in range(3):
            for memory in range(3):
                for uncertainty in range(2):
                    alerts = [policy[mdp.index[(b, severity, urgency, memory, uncertainty)]] in ALERTS for b in range(mdp.bins)]
                    total += 1
                    broken += any(x and not y for i, x in enumerate(alerts) for y in alerts[i + 1:])
    return broken, total


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seeds', type=int, nargs='+', default=[0, 1])
    parser.add_argument('--output', type=Path, default=ROOT / 'results/method_comparison/warning_thresholds.json')
    args = parser.parse_args()
    base = json.loads((REASONING / 'config/warning_policy.json').read_text())
    report = {'live 5-bin grid': regions(model(base), model(base).value_iteration()['policy']), 'sweep': {}, 'slices': {}}
    for key in ('missed_danger', 'unnecessary_alert'):
        for factor in (.25, 1, 4):
            mdp = model(base, 41, **{key: factor})
            report['sweep'][f'{key} x{factor}'] = regions(mdp, mdp.value_iteration()['policy'])
    for bins, episodes, alpha in BUDGETS:
        mdp = model(base, bins)
        best = mdp.value_iteration()['policy']
        starts = [s for s in range(mdp.terminal) if mdp.states[s][3] == 0]
        optimal = policy_value(mdp, best)
        optimum = sum(optimal[s] for s in starts)
        rows = report['slices'][f'{bins} bins, {episodes} episodes, rate {alpha}'] = []
        for seed in args.seeds:
            policy = mdp.train_q(seed=seed, episodes=episodes, steps=30, alpha=alpha, epsilon=.25)['policy']
            broken, total = broken_slices(mdp, policy)
            loss = policy_value(mdp, policy)
            rows.append(dict(seed=seed, broken=broken, slices=total, above_optimal=sum(loss[s] for s in starts) / optimum - 1,
                             alert_differs=sum((policy[s] in ALERTS) != (best[s] in ALERTS) for s in range(mdp.terminal)) / mdp.terminal,
                             value_iteration_broken=broken_slices(mdp, best)[0]))
    print('live 5-bin grid:', report['live 5-bin grid'])
    for label, row in report['sweep'].items():
        print(f'{label:24s}', ' -> '.join(f'{a} from {p:.3f}' for a, p in row))
    for label, rows in report['slices'].items():
        for r in rows:
            print(f"Q-learning, {label}, seed {r['seed']}: no threshold in {r['broken']}/{r['slices']} slices (value iteration "
                  f"{r['value_iteration_broken']}), alert differs in {100 * r['alert_differs']:.1f}% of states, "
                  f"{100 * r['above_optimal']:.2f}% above optimal")
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=1) + '\n')
