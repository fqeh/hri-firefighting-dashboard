# Dataset pilot: right trail and best assembly point

Can one public dataset support value iteration and Q-learning for both route questions of the project: the right trail in the forest, and the best assembly point in the oil facility? Pilot of 30 November 2026.

## Summary

- **Dataset: OpenStreetMap.** It has trails, roads and 23,208 mapped assembly points, so it covers both questions. Value iteration reads the transition model built from the map, and Q-learning samples episodes from that same model.
- **Value iteration gives usable results** on all four maps. In the forest it reduces the average time inside the fire area from 36.0 to 26.7 minutes compared with the nearest exit. On the plant crop, the best assembly point is not the nearest one for 34% of starts.
- **Q-learning works, but less reliably.** On the forest crop it always arrives, from every start and with all three seeds, at 1.7% above value iteration's cost (200,000 episodes). On the other three maps it always arrives from 86–94% of starts, and more training does not consistently help.
- **Accounting for the hazard is what helps.** A hazard-aware shortest path costs at most 2% more than value iteration on every map.
- **The pilot tests route choice, not the project's main contribution** (belief-aware warnings). See [METHOD_COMPARISON.md](METHOD_COMPARISON.md) for that.

## What is real and what is assumed

| Real data | Assumed |
| --- | --- |
| Trails, roads and their lengths (OpenStreetMap) | Walking speed 1.4 m/s |
| Forest exits: trail junctions on a public road (OpenStreetMap) | An edge fully inside the hazard is cut off with probability 1 − exp(−length / 400 m), at most 0.9; 5 minutes lost |
| Assembly points (OpenStreetMap) | Wrong turn with probability 0.25 on an edge fully inside the hazard |
| Fire perimeters (NIFC, 1900–2009) | Cost: minutes + 5 × minutes in the hazard + 200 for finishing at an exit or point in the hazard |
| | Gas plumes: 12 random cones, 800 m long, starting 100 m upwind of a junction within 500 m of an assembly point |

A fire perimeter is the final burned area. The pilot treats it as a static hazard, not as a spreading front.

## Data

| Source | Content used | Licence |
| --- | --- | --- |
| [OpenStreetMap](https://www.openstreetmap.org/copyright), through Overpass | Angeles National Forest (34.17–34.27 N, 117.95–118.10 W): 26,408 elements. Dordrecht, Netherlands (51.776–51.802 N, 4.612–4.662 E): 14,694 elements and 5 assembly points | ODbL 1.0, © OpenStreetMap contributors |
| [NIFC fire perimeter history](https://services3.arcgis.com/T4QMspbfLg3qTGWY/arcgis/rest/services/InterAgencyFirePerimeterHistory_All_Years_View/FeatureServer/0) | 110 perimeters that touch the forest extract; 8 distinct fires cover 10–60% of its trails | Public service; terms not checked |

### Choice of the plant

The tag is [`emergency=assembly_point`](https://wiki.openstreetmap.org/wiki/Tag:emergency=assembly_point). Survey of every site tagged as oil, refinery, petroleum or petrochemical (`survey_sites.py`, 30 November 2026):

- 16 sites contain at least one assembly point. Only one, the MiRO refinery in Karlsruhe, contains two. **No refinery has three or more.**
- Saudi sites have one point each (Ras Tanura, Abqaiq), so there is nothing to choose.
- BASF Ludwigshafen looked promising with six points in the extract, but two are 427 m and 675 m from the connected road network and three others are next to each other.
- **Dordrecht is a petroleum terminal, not a refinery.** It has five distinct points, all within 43 m of the road network.

The survey uses bounding boxes and skips sites without an outline or larger than 0.15° × 0.2°. It depends on how completely volunteers have mapped each site.

## Model

- **State:** the junction where the crew stands. Pass-through points are merged, so each state is a decision.
- **Action:** the edge to take.
- **Transition:** inside a hazard the edge may be cut off (stay, lose time) or the crew may take a wrong turn.
- **Terminal states:** forest exits or assembly points.
- **Scenarios:** 8 fires in the forest (3 in the crop) and 12 plumes at the plant.
- **Scoring:** every policy is scored exactly, by solving its linear system, from every junction. Nothing is estimated from rollouts.
- **Crops:** the forest crop is the 8 km square with most exits. The plant crop is a 1.4 km square with vehicle roads only.

## Results

### Value iteration and baselines

| | Forest | Forest crop | Plant | Plant crop |
| --- | ---: | ---: | ---: | ---: |
| Junctions / edges / goals | 245 / 285 / 8 | 87 / 105 / 3 | 1,275 / 1,755 / 5 | 292 / 350 / 5 |
| Network length | 271 km | 111 km | 78 km | 22 km |
| Average cost: nearest goal, hazard ignored | 401.1 | 573.7 | 24.9 | 67.0 |
| Average cost: hazard-aware shortest path | 333.3 | 504.5 | 17.3 | 23.6 |
| **Average cost: value iteration** | **331.4** | **504.1** | **17.0** | **23.5** |
| Minutes in the hazard: nearest → value iteration | 36.0 → 26.7 | 57.3 → 48.7 | 1.48 → 0.71 | 2.88 → 1.95 |
| Finish in the hazard: nearest → value iteration | 7.2% → 2.6% | 29.0% → 22.4% | 2.3% → 0.0% | 18.9% → 0.1% |
| Starts where the best goal is not the nearest | 12.0% | 6.3% | 8.5% | 33.8% |
| Range over scenarios | 0–42% | 0–14% | 0–56% | 0–67% |
| Value iteration gain over nearest | 69.7 | 69.6 | 7.95 | 43.4 |
| …of which the 200-point finish penalty | 9.1 (13%) | 13.3 (19%) | 4.6 (57%) | 37.6 (87%) |

The plant gains depend on the finish penalty, which is an assumption. The forest gains come mostly from time in the hazard.

### Q-learning

Epsilon-greedy from 0.4 down to 0.05, at most 600 steps per episode, values started at the straight-line walking time, learning rate max(0.1, 1/(1 + 0.05·visits)). Mean of seeds 1–3, with the range of the seeds in brackets.

"Always arrives" is strict: the share of starts from which the final policy cannot get stuck in a loop. "Cost" is relative to value iteration **on those same starts**. The raw average cost must not be compared, because it leaves out the starts that fail, which are the harder ones.

| | Forest | Forest crop | Plant | Plant crop |
| --- | ---: | ---: | ---: | ---: |
| 10,000 episodes: always arrives | 78% (78–79) | 91% (73–100) | 70% (70–71) | 93% (91–98) |
| 10,000 episodes: cost | +4.4% | +17.8% | +0.4% | +1.1% |
| 50,000 episodes: always arrives | 93% (90–98) | **100% (100–100)** | 92% (89–94) | 92% (91–93) |
| 50,000 episodes: cost | +6.2% | +6.7% | +0.8% | +1.9% |
| 200,000 episodes: always arrives | 86% (81–89) | **100% (100–100)** | 94% (89–100) | 92% (89–94) |
| 200,000 episodes: cost | +17.1% | +1.7% | +0.7% | +0.9% |
| 200,000 episodes: same action as value iteration | 97% | 97% | 97% | 98% |

- **The failures are concentrated.** At 200,000 episodes, 6 of 8 forest fires and 7 of 12 plumes on the full plant arrive from every start with all three seeds. One forest fire ("Big", 1900) drops to 20%.
- **A few wrong actions are enough.** Agreement with value iteration is 97–98%, but one pair of junctions pointing at each other traps every start that leads there.
- **More training does not fix it,** probably because the rate never goes below 0.1 and keeps the last values noisy. A rate that decays only late in training is the natural next step; it has not been tested.
- **A constant rate of 0.15,** the value used for the warning MDP, always arrives from 89% (forest crop) and 90% (plant crop) at 200,000 episodes.

### A first schedule that failed

The first runs used 1/(1 + 0.05·visits) with no floor. Q-learning then arrived from only 35% (forest), 41% (forest crop), 50% (plant) and 58% (plant crop) of starts. The almost identical results of three independent seeds pointed to a structural cause: the rate decayed before values could spread from the goals, and the crew looped far from them. On four scenarios with 20,000 episodes, the floor raised arrival from 38–68% to 98–100%. The floor was chosen on those four of the 15 crop scenarios, which are included in the table above.

## Limits

- The gain over a hazard-aware shortest path is small because the only randomness that Dijkstra cannot represent is the wrong turn in smoke. The result supports "account for the hazard", not "value iteration beats other planners".
- Duplicated fires were removed (perimeters that differ on less than 5% of the trail samples). The eight fires still overlap in places.
- Hazards are static, and the crew knows the hazard area. Crew beliefs do not enter the model.
- One plant, one forest, one set of cost constants. No sensitivity analysis on the constants.

## Trust data for contribution (ii)

Neither map can supply the trust parameter that the proposal's warning MDP needs. The best candidate found is [Check or Reject? Trust and Motivation Development in App-Based Warning Systems](https://zenodo.org/records/14284461) (CC-BY-4.0): a fire-warning app study with 265 app participants in study 1 and 58 in study 2, where false alarms significantly lowered trust. It is a small spreadsheet with R scripts. It has been located but not analysed.

## Other candidates

| Candidate | Why not |
| --- | --- |
| [WildfireSpreadTS](https://zenodo.org/records/8006177) (CC-BY-4.0, 607 US fires) | 48.4 GB, too large for the deadline; no routes |
| [PyroRL](https://joss.theoj.org/papers/10.21105/joss.06739) (MIT) | A wildfire evacuation simulator, not a dataset |
| Sam Houston NF and Bastrop (OpenStreetMap) | Trails, but no NIFC perimeter returned for the extract |

## Reproduce

```sh
python3 -I evaluation/dataset_pilot/fetch_data.py     # OpenStreetMap and NIFC extracts, a few minutes
python3 -I evaluation/dataset_pilot/run_pilot.py      # four pilots, three Q-learning seeds, about 30 minutes on a loaded server
python3 -I evaluation/dataset_pilot/survey_sites.py   # oil-site survey, about 45 MB
python3 -I evaluation/dataset_pilot/run_pilot.py forest-crop --rate decay-to-zero --output results/dataset_pilot/first_schedule_rerun   # the failed schedule
python3 -m unittest tests.test_dataset_pilot
```

Python with numpy is enough; no simulator is needed. Data and JSON reports go to `results/dataset_pilot/` (git-ignored). OpenStreetMap changes daily, so a new download can shift the numbers slightly. The results above use data of 30 November 2026 (19:10 UTC forest, 19:39 UTC plant).
