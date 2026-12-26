# Matching native game work

The current measure is original Unity loop throughput with fixed inputs. It is independent of the player's routing, action selection, builds, tactical efficiency and episode survival. The native enemy AI, collisions, physics, cooldowns, damage and game callbacks continue to run. Gameplay here is headless, so this does not measure displayed frame rate.

```
python -B -S pure_result.py matched-results/no-planner26.json
python -B -S -m unittest -q test_pure_result
```

The standard-library example verifies group order, input identity, all pairwise projection checks, completed frames, callback coverage and rates in the de-identified export. It does not contain the private game, executable, recordings, seeds or assets. The private checker reopens the raw Unity measurements and exit receipts, including default job-worker readback. Every controlled frame must advance the engine once. The proposal must remain inactive. Observation, decision and strategy logging counters are zero. The player still has lightweight input, measurement and batch-boundary overhead.

| Crossover | Base updates/s | Variant updates/s | Rate change | Elapsed time change |
|---|---:|---:|---:|---:|
| Hero, system default to one worker | 774.0 | 965.7 | +24.8% | −19.9% |
| Tree, system default to one worker | 640.6 | 921.7 | +43.9% | −30.5% |
| Hero, one to two workers | 975.2 | 784.4 | −19.6% | +24.3% |
| Tree, one to two workers | 911.7 | 793.4 | −13.0% | +14.9% |

Each row uses four independent processes, each replaying a frozen short input. Group rates use summed work over summed warm intervals. The default job worker count was 31 on this host. The single job worker configuration was already in the earlier optimized setup. It must be the baseline for further improvements. These two scenes are a consistency check, with substantial variation between starts. Do not infer a universal gain, full determinism or a change in win rate.

## Artifacts

- `engine_grid.py` changes only the Unity worker argument in the initial compact experiment. `engine_only_review.py` checks the inputs, fixed steps, scaled time, state projection, callback, resource and shutdown receipts.
- `build_engine_only.py` permits a single isolated, instrumented cold epoch without warm policy logging. It requires headless execution, a tape, no native user save, full callbacks and the same virtual clock configuration. The earlier warm-session integration refused this profile. Its failure remains in the local ledger.
- `engine_bench.py` and `engine_sets.py` add class-specific capacity measurements, launch gating and independent per-session checks. The stored worker, cold-start and active-rate denominators remain distinct.
- `resource_sites.py` reads call sites as metadata only. The presence of a call in the code says nothing about runtime cost.
- `staggered_boot.py`, `wait_account.py`, `arrival_contract.py` and `whole_game.py` also document earlier scheduling, waiting and episode-accounting work. Those policy-enabled experiments cannot establish native engine acceleration.
