# Forest demo video

| File | View |
| --- | --- |
| [forest_demo_3d.mp4](media/forest_demo_3d.mp4) | 3D web view only (1096 × 838) |
| [forest_demo_dashboard.mp4](media/forest_demo_dashboard.mp4) | Whole dashboard, with the lookout's decisions (1600 × 900) |

41 seconds, no audio, 2.5× simulation speed. Recorded 1 December 2026.

## What happens

| Video | Simulation | Event |
| ---: | ---: | --- |
| 0:00 | 0 s | The crew starts walking towards Trail A. |
| 0:05 | 12.8 s | A fallen log appears on Trail A. At 13.0 s the crew sees it locally and the UAV detects it. |
| 0:06 | 14.0 s | B4 stays silent (`likely_aware_or_avoiding`). The ToM registered a visual opportunity for the crew at 13.2 s, and the belief that Trail A is blocked reaches 90%. The crew turns back. |
| 0:09 | 22.6–23.5 s | Fire and smoke appear on the Trail B route while the crew walks towards it. B4 issues an explicit warning (`probably_unaware`, P = 0.80). |
| 0:13–0:39 | 31–97 s | The crew returns to Start and takes Trail D. It reaches the safety zone at 97.2 s. |

## How it was made

- **A real run** of forest case F with policy B4, seed 7, crew sight radius 3 m, manual incidents only.
- **Two additions for this run only, not in the repository's scenarios:**
  - a `hazard_fire_smoke` incident on the bypass, at (7, 6);
  - one extra UAV pass over Trail A, so that the UAV sees the log while the crew does.
- **Incidents triggered by position:** the log when the crew reached x = 4.4 m on Trail A; the fire once the crew was on Trail B.
- **Rendering:** the run's telemetry (`/api/state`, about 20 snapshots per simulated second) was recorded live and then replayed into the dashboard frame by frame, because the server renders too slowly for a live screen capture. The camera follows the crew; the UAV camera panel is hidden because its images were not recorded.
- **Selected take:** the fifth attempt. Earlier attempts had no fire, warned before the crew set off on Trail B, or had the UAV see the log only after the crew had turned back. Present it as a selected demonstration, not a typical outcome.

## Limits visible in the video

- **Smoke** is a local cloud that hides hazards right below it from the UAV. It does not spread or reduce the crew's sight, and the fire does not grow.
- **The UAV is not affected by the fire.** It follows a scripted path and flies over it; there is no heat, damage or wind.
- **The dashboard's explanation of the silence** names only the crew's route ("their route avoids it"), not the visual opportunity behind the 90% belief.
