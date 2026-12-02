#!/usr/bin/env python3
"""Slide figures. Offline numbers are read from results/*.json, Gazebo alerts from the Phase 4 and 5 reports."""
import argparse
import json
import re
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt                                                # noqa: E402
from matplotlib.patches import PathPatch                                       # noqa: E402
from matplotlib.path import Path as Shape                                      # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INK, MUTED, GRID, BLUE, ORANGE, GREY = '#191919', '#666666', '#e3e3e3', '#257de0', '#f47230', '#b4b4b4'
CLEAR = dict(facecolor='white', edgecolor='none', pad=1.5)      # keeps gridlines out of value labels
ORDINAL = ('#84b9f3', '#257de0', '#0e3d7e')        # silent, observe, warn
plt.rcParams.update({'font.family': ['Liberation Sans', 'DejaVu Sans'], 'font.size': 14, 'text.color': INK, 'axes.edgecolor': GRID,
                     'axes.labelcolor': MUTED, 'xtick.color': MUTED, 'ytick.color': INK, 'axes.spines.top': False,
                     'axes.spines.right': False, 'axes.spines.left': False, 'axes.grid': True, 'axes.grid.axis': 'x',
                     'grid.color': GRID, 'grid.linewidth': .8, 'axes.axisbelow': True})


def canvas(title, subtitle, note, panels=1, height=5.4, **kw):
    fig, axes = plt.subplots(1, panels, figsize=(11, height), **kw)
    fig.text(.02, .97, title, fontsize=20, weight='bold', va='top')
    fig.text(.02, .89, subtitle, fontsize=13, color=MUTED, va='top')
    fig.text(.02, .02, '\n'.join(textwrap.wrap(note, 150)), fontsize=10.5, color=MUTED, va='bottom')
    return fig, axes


def bar(ax, y, value, color, thick, start=0.):
    """Horizontal bar: square at the baseline, rounded at the data end."""
    x0, x1 = ax.get_xlim()
    box = ax.get_window_extent()
    rx, ry = 5 * (x1 - x0) / box.width, 5 * abs(ax.get_ylim()[1] - ax.get_ylim()[0]) / box.height
    end, rx = start + value, min(rx, value)
    lo, hi = y - thick / 2, y + thick / 2
    points = [(start, lo), (end - rx, lo), (end, lo), (end, lo + ry), (end, hi - ry), (end, hi), (end - rx, hi), (start, hi), (start, lo)]
    codes = [1, 2, 3, 3, 2, 3, 3, 2, 79]
    ax.add_patch(PathPatch(Shape(points, codes), facecolor=color, edgecolor='none', zorder=2))


def rows(ax, names, xmax):
    ax.set_ylim(len(names) - .5, -.5)
    ax.set_xlim(0, xmax)
    ax.set_yticks(range(len(names)), names)
    ax.tick_params(length=0)


def decision(data):
    d = data['decision_methods']['default costs']
    order = [('Value iteration', 'Value iteration'), ('Q-learning', 'Q-learning'), ('Expected loss (live default)', 'Expected loss (live default)'),
             ('B3 warn for every hazard', 'B3 · warn for every hazard'), ('B2 warn when near', 'B2 · warn when near')]
    fig, ax = canvas('Decision: all three decision methods beat the fixed warning rules',
                     'Expected loss per new hazard in the warning MDP (lower is better). Blue: decision methods. Grey: fixed rules.',
                     f"Offline score in the project's own 270-state model with hand-set costs; value iteration is optimal by construction. "
                     f"Q-learning: 18,000 episodes, mean of 3 seeds. B1 (never warn) scores {d['B1 never warn']['loss']:.1f} and is not drawn.")
    fig.subplots_adjust(left=.27, right=.95, top=.76, bottom=.2)
    rows(ax, [n for _, n in order], 37)
    for i, (k, _) in enumerate(order):
        bar(ax, i, d[k]['loss'], GREY if k[0] == 'B' else BLUE, .5)
        extra = '' if not i else f"   +{100 * d[k]['above_optimal']:.1f}%" if i < 3 else f"   +{100 * d[k]['above_optimal']:.0f}%"
        ax.text(d[k]['loss'] + .4, i, f"{d[k]['loss']:.2f}{extra}", va='center', fontsize=14, bbox=CLEAR)
    ax.set_xlabel('Expected loss')
    return fig


def threshold(data):
    sweep = data['warning_thresholds']['sweep']
    names = {'missed_danger': 'Missed danger', 'unnecessary_alert': 'False alarm'}
    keys = list(sweep)
    fig, ax = canvas('Warning threshold: false-alarm cost moves it, miss cost barely does',
                     'Action chosen by value iteration for each estimated probability that the crew holds a false belief',
                     'Offline, 41-bin grid: new hazard, severity 1.0, low urgency, low uncertainty. Trust is not in the model.')
    fig.subplots_adjust(left=.22, right=.95, top=.72, bottom=.2)
    labels = [f"{names[k.rsplit(' x', 1)[0]]} cost ×{k.rsplit(' x', 1)[1]}" for k in keys]
    positions = [i + (.5 if i > 2 else 0) for i in range(len(keys))]
    ax.set_ylim(positions[-1] + .6, -.6)
    ax.set_xlim(0, 1)
    ax.set_yticks(positions, labels)
    ax.tick_params(length=0)
    gap = 2 / ax.get_window_extent().width * 2
    for y, k in zip(positions, keys):
        limits = [p for _, p in sweep[k]] + [1.]
        for j, color in enumerate(ORDINAL):
            ax.barh(y, limits[j + 1] - limits[j] - gap, left=limits[j], height=.55, color=color, zorder=2)
        ax.text(limits[2] + .012, y, f'warn from {limits[2]:.3f}' if limits[2] * 100 % 1 > .01 else f'warn from {limits[2]:.2f}', color='white', va='center', fontsize=13)
    for j, (name, color) in enumerate(zip(('Silent', 'Observe first', 'Warn'), ORDINAL)):
        fig.text(.22 + (0, .11, .27)[j], .785, '■', color=color, fontsize=16, va='center')
        fig.text(.242 + (0, .11, .27)[j], .787, name, fontsize=13, va='center')
    ax.set_xlabel('P(false belief)')
    return fig


def inference(data):
    d = [r for r in data['inference_methods'] if r['stage'] == 'after fork']
    names = [f"β = {r['beta']:g}" + (' (as assumed)' if r['beta'] == 1.2 and r['lapse'] == .03 else '') +
             (f", lapse {r['lapse']:g}" if r['lapse'] != .03 else '') for r in d]
    fig, axes = canvas('Inference: theory of mind misses fewer crews, but raises more false alarms',
                       'Simulated crews in forest case F, after the choice at Fork. Accuracy is almost equal '
                       f"({100 * d[0]['methods']['HMM + ToM']['accuracy']:.1f}% and {100 * d[0]['methods']['Heading rule']['accuracy']:.1f}% for the assumed crew).",
                       'Offline: 1,500 aware and 1,500 unaware simulated crews per row; no human participants. Lower β: less predictable crew. '
                       'Before Fork, every method is at chance (50%).', 2, sharey=True)
    fig.subplots_adjust(left=.19, right=.97, top=.68, bottom=.21, wspace=.08)
    for ax, key, title in zip(axes, ('missed_unaware', 'false_alarms_on_aware'), ('Unaware crews missed', 'False alarms on aware crews')):
        rows(ax, names, 48)
        ax.set_title(title, fontsize=14, weight='bold', loc='left')
        for i, r in enumerate(d):
            a, b = (100 * r['methods'][m][key] for m in ('HMM + ToM', 'Heading rule'))
            ax.plot([a, b], [i, i], color=GRID, lw=3, zorder=1)
            for v, color, other in ((a, BLUE, b), (b, ORANGE, a)):
                ax.plot(v, i, 'o', ms=12, color=color, mec='white', mew=2, zorder=3)
                ax.text(v + (1.4 if v >= other else -1.4), i, f'{v:.1f}', ha='left' if v >= other else 'right', va='center', fontsize=12.5,
                        bbox=CLEAR, zorder=2)
        ax.set_xlabel('% of crews')
        ax.set_xlim(-4, 50)
    for j, (name, color) in enumerate((('HMM + theory of mind', BLUE), ('Heading rule', ORANGE))):
        fig.text(.19 + .24 * j, .785, '●', color=color, fontsize=16, va='center')
        fig.text(.211 + .24 * j, .787, name, fontsize=13, va='center')
    return fig


def routes(data):
    names = [('nearest goal, hazard ignored', 'Nearest goal'), ('hazard-aware shortest path', 'Hazard-aware\nshortest path'),
             ('value iteration', 'Value iteration')]
    fig, axes = canvas('Routes: accounting for the hazard cuts the time spent in it',
                       'Average minutes inside the hazard, over every starting junction', 'Offline on OpenStreetMap maps. Forest: 8 recorded NIFC '
                       'fire perimeters used as static hazards. Plant: 12 simulated gas plumes. Blocking probabilities and costs are assumed. '
                       'Scales differ between panels.', 2, sharey=True)
    fig.subplots_adjust(left=.17, right=.97, top=.72, bottom=.24, wspace=.1)
    for ax, pilot, title in zip(axes, ('forest', 'plant-crop'), ('Forest: right trail (real fires)', 'Plant: best assembly point (simulated plumes)')):
        m = data[pilot]['methods']
        top = max(m[k]['hazard_minutes'] for k, _ in names)
        rows(ax, [n for _, n in names], top * 1.2)
        ax.set_title(title, fontsize=14, weight='bold', loc='left')
        for i, (k, _) in enumerate(names):
            v = m[k]['hazard_minutes']
            bar(ax, i, v, GREY if i == 0 else BLUE, .46)
            ax.text(v + top * .02, i, f'{v:.1f}' if top > 10 else f'{v:.2f}', va='center', fontsize=14, bbox=CLEAR)
        ax.set_xlabel('Minutes in the hazard')
    return fig


def qlearning(data):
    pilots = [('forest', 'Forest'), ('forest-crop', 'Forest crop'), ('plant', 'Plant'), ('plant-crop', 'Plant crop')]
    key = 'Q-learning, 200000 episodes'
    fig, ax = canvas('Q-learning on real maps: fully reliable only on the forest crop',
                     'Starts from which the learned policy always arrives. Value iteration always arrives from 100% of starts.',
                     'Offline, 200,000 episodes. Bar: mean of 3 seeds; dots: each seed. Cost is compared with value iteration on the starts that arrive. '
                     'The learning rate was corrected after a first schedule failed (35–58%).')
    fig.subplots_adjust(left=.2, right=.74, top=.76, bottom=.24)
    rows(ax, [f"{n}\n({data[p]['junctions']:,} junctions)" for p, n in pilots], 105)
    ax.set_xticks(range(0, 101, 20), [f'{x}%' for x in range(0, 101, 20)])
    for i, (p, _) in enumerate(pilots):
        m = data[p]['methods'][key]
        bar(ax, i, 100 * m['always_arrives'], BLUE, .46)
        for s in m['always_arrives_by_seed']:
            ax.plot(100 * s, i, 'o', ms=9, color='white', mec=INK, mew=1.5, zorder=4, clip_on=False)
        ax.text(1.04, i, f"{100 * m['always_arrives']:.0f}%   cost +{100 * (m['cost_over_vi_same_starts'] - 1):.1f}%",
                transform=ax.get_yaxis_transform(), va='center', fontsize=14)
    ax.set_xlabel('Share of starting junctions')
    return fig


def accuracy(data):
    after = [r for r in data['inference_methods'] if r['stage'] == 'after fork']
    before = [r for r in data['inference_methods'] if r['stage'] == 'before fork']
    names = {(1.2, .03): 'As assumed (β 1.2)', (.6, .03): 'Less predictable (β 0.6)', (.3, .03): 'β 0.3',
             (.15, .03): 'Almost random (β 0.15)', (1.2, .15): '15% random moves'}
    fig, ax = canvas('RQ1: the false belief shows only when the crew picks a trail',
                     'Accuracy at telling unaware from aware crews, before and after the choice at Fork',
                     'Offline: 1,500 aware and 1,500 unaware simulated crews per row, forest case F. No human participants. '
                     'Before Fork, aware and unaware crews walk the same way. Oil site not evaluated.')
    fig.subplots_adjust(left=.25, right=.76, top=.74, bottom=.21)
    ax.set_ylim(len(after) - .5, -.5)
    ax.set_xlim(46, 101)
    ax.set_yticks(range(len(after)), [names[r['beta'], r['lapse']] for r in after])
    ax.tick_params(length=0)
    ax.set_xticks(range(50, 101, 10), [f'{x}%' for x in range(50, 101, 10)])
    for i, (a, b) in enumerate(zip(after, before)):
        tom, rule, start = (100 * r['methods'][m]['accuracy'] for r, m in ((a, 'HMM + ToM'), (a, 'Heading rule'), (b, 'HMM + ToM')))
        ax.plot([start, max(tom, rule)], [i, i], color=GRID, lw=3, zorder=1)
        ax.plot(start, i, 'o', ms=12, color=GREY, mec='white', mew=2, zorder=3)
        ax.plot(rule, i, 'o', ms=12, color=ORANGE, mec='white', mew=2, zorder=3)
        ax.plot(tom, i, 'o', ms=12, color=BLUE, mec='white', mew=2, zorder=4)
        ax.text(1.04, i, f'ToM {tom:.1f}%   rule {rule:.1f}%', transform=ax.get_yaxis_transform(), va='center', fontsize=13.5)
    for x, name, color in ((.25, 'Before Fork (any method)', GREY), (.48, 'After: HMM + theory of mind', BLUE), (.74, 'After: heading rule', ORANGE)):
        fig.text(x, .785, '●', color=color, fontsize=15, va='center')
        fig.text(x + .02, .787, name, fontsize=12, va='center')
    return fig


def alerts(report, heading):
    """Alerts (informed, uninformed) per policy from a markdown table of a validation report."""
    text = (ROOT / 'docs' / report).read_text().split(heading, 1)[1]
    rows = re.findall(r'^\| (B[1-4]|Oracle)[^|]*\| *(\d)(?: */ *(\d) *\|| *\| *(\d) *\|)', text, re.M)
    found = {}
    for name, first, slash, column in rows:
        found.setdefault(name, (int(first), int(slash or column)))
    assert list(found) == ['B1', 'B2', 'B3', 'B4', 'Oracle'], found
    return found


def transfer(_):
    sites = (('Forest', alerts('PHASE4_VALIDATION.md', '## Verified matched comparison')),
             ('Oil facility', alerts('PHASE5_VALIDATION.md', '## Matched operator comparison')))
    names = {'B1': 'B1 · never warn', 'B2': 'B2 · warn when near', 'B3': 'B3 · warn for every hazard', 'B4': 'B4 · belief-aware (ours)',
             'Oracle': 'Oracle (knows the belief)'}
    fig, ax = canvas('RQ3: in both sites, only B4 acts like the oracle',
                     'Did the robot warn about the blocked route? Human who knows / does not know about it',
                     'Gazebo, one seed-7 run per cell (Phase 4 and 5 reports, November 2026, an earlier forest map). A demonstration, not statistics. '
                     'In the informed runs the chosen safe route is also visible to the policy.')
    fig.subplots_adjust(left=.25, right=.98, top=.7, bottom=.16)
    ax.grid(False)
    ax.set_xlim(0, 4.2)
    ax.set_ylim(5, 0)
    ax.set_xticks([])
    ax.spines['bottom'].set_visible(False)
    ax.set_yticks([i + .5 for i in range(5)], list(names.values()))
    ax.get_yticklabels()[3].set_weight('bold')
    ax.tick_params(length=0)
    for s, (site, table) in enumerate(sites):
        left = s * 2.2
        ax.text(left + 1, -.62, site, ha='center', va='center', fontsize=15, weight='bold')
        for c, who in enumerate(('Knows', "Doesn't know")):
            ax.text(left + c + .5, -.2, who, ha='center', va='center', fontsize=13, color=MUTED)
            for r, policy in enumerate(names):
                n, same = table[policy][c], table[policy][c] == table['Oracle'][c]
                ax.add_patch(plt.Rectangle((left + c + .02, r + .06), .96, .88, facecolor=BLUE if same else '#fde3d5', edgecolor='none'))
                label = ('Warns' if n else 'Silent') + ('' if same else '  ✕')
                ax.text(left + c + .5, r + .5, label, ha='center', va='center', fontsize=14, color='white' if same else INK)
    for x, name, color in ((.25, 'Same as the oracle', BLUE), (.45, '✕ Different (false alarm or missed)', '#fde3d5')):
        fig.text(x, .115, '■', color=color, fontsize=16, va='center')
        fig.text(x + .022, .117, name, fontsize=12.5, va='center')
    return fig


FIGURES = {'1_decision': decision, '2_warning_threshold': threshold, '3_inference': inference, '4_routes': routes, '5_qlearning': qlearning,
           'RQ1_accuracy': accuracy, 'RQ2_threshold': threshold, 'RQ3_same_policy': transfer}

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--results', type=Path, default=ROOT / 'results')
    parser.add_argument('--output', type=Path, default=ROOT / 'results/figures')
    args = parser.parse_args()
    data = {p.stem: json.loads(p.read_text()) for folder in ('method_comparison', 'dataset_pilot') for p in (args.results / folder).glob('*.json')}
    args.output.mkdir(parents=True, exist_ok=True)
    for name, draw in FIGURES.items():
        figure = draw(data)
        figure.savefig(args.output / f'{name}.png', dpi=180, facecolor='white')
        plt.close(figure)
        print(args.output / f'{name}.png')
