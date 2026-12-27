# Contact planning and measured execution

This directory contains analysis tools for a research branch of SkulGym. The numerical simulator proposes inputs. The retail player, physics, enemies, loot, cooldowns and collisions remain in the original game. No state is written into the engine by this planner.

## Reuse boundary

The following sources under [SkulPilot/src](../../SkulPilot/src) are independent of Unity. Use the same assembly as the adapter. No trained checkpoint or past episode log is needed.

| File | Responsibility |
|---|---|
| MotionFeedback.cs | Causal per-form stride, gravity, jump and dash estimates from previously issued commands and measured responses |
| MotionWorld.cs | Short-duration predictions on measured solid, one-way and overhead segments |
| ContactPlanner.cs | Reverse shortest path over arrival locations, bounded control rollout, candidate rejection and airborne suffix correction |
| DepartureFeedback.cs | Separate input acknowledgement from physical departure, time subsequent probes |
| TripBudget.cs | Compare measured exposure and extra time to optional utility in the same units |

These interfaces assume a two-dimensional, fixed-control-rate platformer. The Skul adapter scales velocities to a 60 Hz interval. Shape, collision normals, timing, action availability, gravity, dash displacement, utility units and the acknowledgement mask require fresh calibration in a different game. Shared source does not establish parameter transfer. Structural changes and delayed inputs deserve separate checks.

The planner validates a short prefix of a complete proposed route. The suffix can contain an impossible contact. A local budget overrun, estimated risk, a moving platform or a changing target can leave the previous controller in charge. No completeness or optimality claim is made. Training and official evaluation are independent.

## Replay contract

An observation contains a monotone control index, a room and collision-version counter, the final mask to be sent at this control, the mask read back for the preceding control, the actor form and dimensions, grounded/ceiling flags and the world-space foot position. Optional motion-only logging has gaps. Replays must censor them. IDs are local to the observation stream. `actions.bin` is little-endian unsigned 32-bit masks. The other files are UTF-8 tabular observations.

1. Use [inspect_contacts.py](../../SkulPilot/tests/inspect_contacts.py) on a private episode folder to check the input tape, sparse state overlap and actual first contacts. Write to a new file.
2. Use route_cycles.py and motion_receipt.py with the folder, contacts file and a fresh output file. They separate a closed route under a stable target from a switch, missing observation, intervening action or a command that did not take effect.
3. Compile ReplayFlight.cs with MotionWorld.cs and MotionFeedback.cs. Use score_flight.py with the executable, folder, contacts file and output path. These forecasts condition on recorded subsequent **buttons**. Do not attribute such a result to the online controller. The label is the observed first support, not the intended platform.
4. The [online velocity replay](../../SkulPilot/tests/MotorReplay.cs) checks one-step predictions using only the past and the current command. Validate in a fresh process per episode. Keep the persistence baseline and all negative comparisons.
5. Optional outcome measurements and parameterized tests are in [SkulPilot/tests](../../SkulPilot/tests). No raw commercial files, saved games, credentials or private host logs are needed for the synthetic tests.

## Minimal offline tests

From SkulPilot, using a .NET Framework C# compiler, build each row into its own executable. The underlying classes do not depend on Unity or the game.

| Test entry | Include these files from src |
|---|---|
| tests/MotorReplay.cs | MotionFeedback.cs |
| tests/CheckContact.cs | MotionFeedback.cs, MotionWorld.cs, ContactPlanner.cs |
| tests/DepartureCheck.cs | MotionFeedback.cs, DepartureFeedback.cs |
| tests/TripCheck.cs | TripBudget.cs |

Run the test executables without arguments. The optional CLI in MotorReplay also accepts a steering.tsv path. Standalone offline motion checks exercise geometry and control assumptions. Evaluate separately in an isolated original game before accepting any behavioral change.
