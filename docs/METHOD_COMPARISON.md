# Method comparison

Which decision and inference methods work better in this project, and which of them meet the proposal's contributions. Everything here is offline analysis on the project's own models (30 November 2026). **None of it is a Gazebo result or human data.**

## Summary

- **Decision.** Value iteration is the reference. Q-learning is 4.7% above its loss with the project's default training and 0.1–0.3% above with more training. The live default (expected loss) is 12.2% above. All three are far ahead of the fixed rules B1–B3.
- **Inference.** Before the crew chooses a trail, no method can tell an aware crew from an unaware one. After the choice, HMM + theory of mind is right for 97.4% of simulated crews, and a simple heading rule for 97.7%.
- **Contributions.** Value iteration supports (i) and the cost part of (ii). Q-learning does too, but needs more training than the project's default. No method models trust, so that part of (ii) is open. The evaluation in (iii) has not been run on the current maps.
- **Two known issues** affect how the demo cases E and F should be explained. They are documented here and not fixed.

## Methods and course material

| Method | Where it is used | Course session |
| --- | --- | --- |
| Boltzmann-rational choice (β = 1.2, lapse .03) | How a crew picks a trail given its beliefs | W2·D1 |
| Bayesian theory of mind | Likelihood of an observed move under each belief | W2·D1 |
| Hidden Markov model (HMM), one four-state filter per trail | Belief over time | W2·D2 |
| Expected-loss decision | Live default for B4 | W3·D1 (one-step cost) |
| MDP with value iteration | Optional live engine ("Decision engine") | W3·D1, W3·D2 |
| Q-learning | Frozen table, command line only | W3·D2 |
| Trust | Only inside the simulated crew (`response_model.py`) | W1·D2 |

Policy iteration is used in this comparison only. Inverse reinforcement learning is not used.

## Decision methods

Exact expected loss in the 270-state warning MDP, averaged over hazards the crew has not been warned about. Lower is better. Q-learning: 18,000 episodes, mean of three seeds.

| Method | Loss | Above optimal | Same action as value iteration |
| --- | ---: | ---: | ---: |
| Value iteration (and policy iteration) | 9.98 | – | 100% |
| Q-learning | 10.45 | 4.7% | 89% |
| Expected loss (live default) | 11.20 | 12.2% | 89% |
| B3, warn for every hazard | 25.69 | 157% | 71% |
| B2, warn when near | 29.35 | 194% | 58% |
| B1, never warn | 152.30 | 1426% | 20% |

**Value iteration wins by construction:** it optimises the loss that scores it. The useful result is the distance of the others from it.

Sensitivity to the hand-set costs (loss; Q-learning with one seed):

| Costs | Value iteration | Q-learning | Expected loss | Best fixed rule |
| --- | ---: | ---: | ---: | ---: |
| Missed danger ×0.25 | 6.78 | 6.95 | 8.45 | 14.11 (B3) |
| Missed danger ×4 | 22.72 | 23.50 | **23.35** | 72.00 (B3) |
| False alarm ×4 | 13.28 | 13.74 | 19.62 | 32.31 (B3) |
| False alarm ×10 | 16.82 | 17.74 | 32.54 | 45.55 (B3) |
| Interruption ×5 | 15.04 | 16.25 | 19.84 | 32.02 (B3) |
| Exposure and missed danger ×0.1 | 3.50 | 3.77 | 5.87 | 6.05 (B2) |

Expected loss overtakes Q-learning when missed danger is expensive, and its lead over B2 is narrow when danger is cheap.

## Inference methods

1,500 aware and 1,500 unaware simulated crews per condition, forest case F, up to the choice at Fork. The crews follow the choice model the estimator assumes, except where the first column says otherwise.

| Crew | Method | Accuracy | Brier | Unaware crews missed | False alarms on aware crews |
| --- | --- | ---: | ---: | ---: | ---: |
| β 1.2, as assumed | HMM + ToM | 97.4% | 0.113 | 1.9% | 3.3% |
| | Heading rule | 97.7% | 0.027 | 3.1% | 1.4% |
| β 0.6 | HMM + ToM | 93.4% | 0.126 | 7.7% | 5.5% |
| | Heading rule | 93.5% | 0.055 | 9.3% | 3.8% |
| β 0.3 | HMM + ToM | 81.1% | 0.166 | 19.8% | 18.1% |
| | Heading rule | 81.7% | 0.127 | 22.4% | 14.2% |
| β 0.15 | HMM + ToM | 66.0% | 0.218 | 24.9% | 43.1% |
| | Heading rule | 70.0% | 0.197 | 32.3% | 27.7% |
| β 1.2, lapse .15 | HMM + ToM | 90.7% | 0.139 | 3.9% | 14.7% |
| | Heading rule | 90.4% | 0.076 | 10.4% | 8.7% |

- **Before Fork**, every method is at 50%: an aware and an unaware crew walk the same way.
- **HMM + ToM misses fewer unaware crews** in all five conditions, which is the costlier error here. It raises more false alarms on aware crews, and its probabilities are less well calibrated (higher Brier score).
- **The HMM dynamics add almost nothing:** removing them changes accuracy by 0.1 points at most. Runs to Fork are short compared with the transition rate (.998 per second).
- The heading rule is specific to this fork. It would have to be rewritten for another map.

## Proposal contributions

| Contribution | Value iteration | Q-learning |
| --- | --- | --- |
| (i) False-belief inference with an asymmetric-cost decision | Yes | Yes |
| (ii) Threshold as a function of miss and false-alarm cost | Yes | Yes on the live 5-bin grid with more training; not yet on a 41-bin grid |
| (ii) Threshold as a function of trust | **No** | **No** |
| (iii) Testbed with two contrasting fire scenarios, evaluated | Engine-independent; evaluation not done | Same |

**Cost thresholds.** Value iteration on a 41-bin grid (new hazard, severity 1.0, low urgency, low uncertainty) has two thresholds:

| Cost | Silent → observe | Observe → warn |
| --- | ---: | ---: |
| Missed danger ×0.25 / ×1 / ×4 | 0.10 / 0.05 / 0.025 | 0.325 / 0.35 / 0.30 |
| False alarm ×0.25 / ×1 / ×4 | 0.05 / 0.05 / 0.05 | 0.075 / 0.35 / 0.70 |

- The false-alarm cost moves the warning threshold strongly. The miss cost mostly moves the decision to observe first.
- Without the option to observe, the break-even is `p* = (F + K) / (H·e + F)`: F is the false-alarm cost, K the interruption, delay and repeat costs, H the harm and e the effectiveness of the warning (`warning_threshold` in `warning_model.py`).
- The live grid has 5 bins, so 0.69 and 0.83 both become 0.75. With it, value iteration observes from 0.25 and warns from 0.50.

**Q-learning training.** A slice has no threshold when the policy alerts at some probability but not at a higher one. Value iteration has none. Q-learning, two seeds:

| Grid | Episodes | Learning rate | Slices without a threshold (of 54) | Loss above optimal |
| --- | ---: | ---: | ---: | ---: |
| 5 bins (live), project default | 18,000 | .15 | 3 and 7 | 5.0% and 4.6% |
| 5 bins | 200,000 | .15 | 0 and 1 | 1.5% and 0.9% |
| 5 bins | 200,000 | .03 | **0 and 0** | **0.3% and 0.1%** |
| 41 bins | 60,000 | .15 | 49 and 49 | 19.1% and 20.2% |
| 41 bins | 600,000 | .15 | 37 and 33 | 3.8% and 4.0% |
| 41 bins | 600,000 | .03 | 28 and 28 | 1.5% and 1.4% |

Too little training explains most of the gap. On 41 bins a single wrong state breaks a slice, so the count stays high when the loss is already close to optimal.

**Trust.** The proposal defines the MDP state with a trust level, where false alarms lower later compliance. The implemented state has probability bin, severity, urgency, memory and uncertainty, but no trust. Two options:
1. **Add trust to the MDP state (recommended).** The [warning-app trust data](DATASET_PILOT.md#trust-data-for-contribution-ii) could inform the parameter.
2. **Reword contribution (ii)** to miss and false-alarm costs only.

## Known issue: the evidence gate

B4 waits for an informative crew action before a non-emergency warning. `RouteToM.action` counts an action as informative when the likelihoods under the four beliefs differ by more than 1e-9.

| | Four routes (current) | Without Trail D |
| --- | ---: | ---: |
| P(Start → Fork), crew believes A open and safe | 0.89932 | 0.90432 |
| P(Start → Fork), crew believes A blocked | 0.89875 | 0.90432 |
| Belief that A is open: before → after this step | 0.700 → 0.695 | 0.700 → 0.695 |
| Informative actions after this step | **1** | 0 |
| Belief after Fork → Trail A | 0.835 | 0.835 |

- **Consequence:** in case F, B4 warns at 9.0 s on the prior (0.69) instead of at 11.5 s on evidence (0.83). The drop from 0.700 to 0.695 comes from the HMM dynamics and appears on both maps.
- **Cause:** the presentation build added Trail D from Start. Earlier text said that the first step reveals the crew's belief. That was wrong and has been corrected.
- **Proposed fix (not applied):** require a minimum likelihood ratio instead of 1e-9, then re-run case F.

## Known issue: the declared route

`/hri/human_intent` publishes the crew's planned path, and that path is computed from the crew's private knowledge.

| Crew | Declared path at Start |
| --- | --- |
| Unaware (F) | start → fork → **trail_a** → safety |
| Aware (E) | start → fork → **trail_b** → merge → safety |

In case E the path avoids Trail A from 4.1 s, so the hazard is not on the declared route and B4 stays silent. **E therefore does not show that the inference prevents a false alarm.** A test of the inference would need to hide the declared route.

## Not done

- The B1–B4 and oracle matrix on cases E and F of the current map (about 40 trials, 3–4 hours of simulation).
- The matched Gazebo comparisons on record use one seed-7 run per cell: forest on an earlier map ([Phase 4](PHASE4_VALIDATION.md)) and oil facility ([Phase 5](PHASE5_VALIDATION.md)). In both, B4 stayed silent for the informed human and warned the uninformed one, like the oracle; B3 also warned the informed human. They have not been repeated on the current forest map or with more seeds.
- Earlier matrices (`RESULTS.md`, `results/report/`) predate the current map, observers and costs. The evaluation README ties the older scripts to `tom:=false` runs, so they say little about this policy.
- The choice between adding trust and rewording contribution (ii).

## Reproduce

```sh
python3 evaluation/method_comparison/decision_methods.py      # decision table and sensitivity
python3 evaluation/method_comparison/warning_thresholds.py    # thresholds, Q-learning training (about 3 minutes)
python3 evaluation/method_comparison/inference_methods.py     # inference table
python3 evaluation/method_comparison/evidence_gate.py         # both known issues
```

No simulator is needed. JSON output goes to `results/method_comparison/` (git-ignored).
