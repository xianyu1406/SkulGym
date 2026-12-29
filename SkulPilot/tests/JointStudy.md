# Checking the joint decision observer

This opt-in study runs in an isolated offline player. It leaves the controller's chosen actor, movement keys, clocks, combat and physics untouched. It still adds work to a live process. A modified wall-time schedule can affect the same controller, so treat these as diagnostic observations and compare timing before attempting an intervention.

Use the existing private trajectory recorder with GYM_LIFT_PREVIEW=observe, GYM_AIR_STUDY=observe, GYM_OUTCOME_STUDY=observe and GYM_JOINT_STUDY=observe. Omitting the last variable disables this addition. All new streams belong in the same isolated trajectory folder as actions.bin. No retail files or previously collected training traces are needed to run the standalone checks.

Run in PowerShell from SkulPilot with .NET Framework's 64-bit compiler.

```powershell
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$base = @('src\MotionFeedback.cs','src\MotionWorld.cs','src\JointHorizon.cs')
& $compiler /nologo /optimize+ /codepage:65001 /nowarn:0649 /out:CheckJoint.exe @base src\StrikeLedger.cs tests\CheckJointHorizon.cs
.\CheckJoint.exe
& $compiler /nologo /optimize+ /codepage:65001 /nowarn:0649 /out:ReplayJoint.exe @base src\JointTape.cs tests\CheckJointTape.cs
.\ReplayJoint.exe
.\ReplayJoint.exe "$episode\joint-inputs.bin" "$output\shadow.tsv" "$output\opponents.tsv"
```

The replay tool creates new files exclusively. Use fresh output paths. Verify the exit code before any analysis. The reader independently reconstructs the world, controls, dynamics and target set and must reproduce all decision fields byte for byte on the same runtime. It then changes each of five inputs separately. The companion joint_evidence.py in the platform-motion research branch links these outputs to actions.bin, callbacks, target scores and observation counts.

## What is observed

- Every sixth control with comparable state and a valid target, simulate a common set of legal motion options for 22 intervals at three horizontal speed scales. Stored inputs contain dynamic enemies, oriented current threat bounds, available movement resources, learned movement rates and the collider geometry. The default reach is a conservative generic proxy scaled by prior contact evidence. Future healing and future invulnerability have no assumed value.
- Online, a disjoint 22-step window starts at an eligible final basic strike edge. The previous key must be observed on the next frame. Compare the first positive credited victim with the intended actor. Multiple victims at the first timestamp, a missing readback, a form or room change, a broken observation sequence and incomplete windows remain censored. A credited effect can originate in an earlier attack or an item. This proxy does not identify a causal source.
- Keep only the latest 32 completed windows for each observed form in this session. Zero prior successful contacts gives no support for spending visible health to purchase an untested opportunity. The empirical conversion proxy is successes divided by observations plus one. It is an exploratory assumption. Full health, available shields and lethal danger are separate.
- The incumbent trajectory is the best simulated option toward the incumbent target. The actual final key may have come from a separate controller, including emergency defense or a higher priority objective. Same-input ablations describe a change in prediction or recommendation only. Do not substitute them for observed benefits from randomized trials. Track omitted states and disallow silently truncated candidates.

No game content, model weights, private logs, user saves or recordings are part of these instructions.
