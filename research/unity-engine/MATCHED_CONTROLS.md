# What an equal action tape verifies

The measured clients execute in an independent copy of the original game with a null graphics device. The online player, planner, training and per-frame state scan are off. The bridge supplies a mask on each real game update. It records the mask and the applied input, update and physics callbacks, clock and visible game fields. Samples use an existing engineering fixture. Their frame counts do not measure win probability or human-equivalent play.

## Memory and processor placement

Run the two exports without the game or third-party modules.

```text
python -B -S balanced_runs.py matched-results/balanced-engine_gc26.json
python -B -S balanced_runs.py matched-results/balanced-engine_l3_26.json
python -B -S -m unittest test_balanced_runs
```

Each file contains 18 cold launches over two scenes. The six matched blocks contain all permutations of the three settings. Each position is balanced within each scene. Recompute each candidate-to-reference ratio inside the block and combine all six with equal weight on the logarithmic scale. Report individual scene directions and the range when dropping one block. That range measures sensitivity to individual blocks. Repeated runs of the same two scenes do not estimate variation across new levels.

The more frequent collection settings saved about 2% of peak private allocation with a 2.7% lower active rate and 39% higher P99 inter-frame latency. Pinning the game to one cache group produced opposite directions between scenes. Neither change was enabled by default.

## A route where fixed input loses contact with the original game

The native witness in a 38,400-command castle replay remained aligned to the supplied button levels. All four clients reached room counter 3 at the input limit. The recording that supplied those inputs had reached 22 at the same point. The first observed position difference coincided with a paused transition. The global random-state witness already differed before the first controlled update. A map sensor disabled in engine-only mode is marked unobserved in the follow-up, even if its reserved column contains zero. See `route_prefix.py` for the equal-length endpoint and separate treatment of levels, edges and observations. These runs cannot establish a speedup for an equivalent route.

## A controlled title clock

A title-only experiment targets one of three initial physics residuals before the level starts, with unchanged rendering geometry and full gameplay updates. The ordinary title and the fixed-interval title are separate controls. At a previously identified slow-motion transition, the three targets predicted 2, 3 and 4 updates, respectively. Both repeats of each intervention produced the expected count. One pair still diverged in combat later in the sequence. This result applies to the initial time origin only. The experiment makes no changes to the physics step during gameplay.

`title_residual.py` prepares a separate local build and assignments. For the initial ten-run design, `title_packing.py` supplies the single reference tape for each four-command group used by the existing launcher. `title_response.py` verifies the original assignment, title chronology and clocks, and the realized controls. All commercial game files, application state, seeds and recordings remain private. The public repository does not launch the game by itself.
