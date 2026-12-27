# Offline verification of a ground route choice

This branch extends the isolated observation build at 3732413. Only existing paired solves in the private, headless evidence workflow are recorded. Normal play and the released policy are unchanged. No game state can be restored from a record. No game or account data is needed to exercise the synthetic fixtures.

## What is captured

The body, measured dynamics, support geometry, current directed edge prices, executed prefix, remembered reachability and applied handoff observations are saved before Solve. The three outputs include the original, its positive control and the alternative with handoff observations removed. All plan fields and work counters are compared. Inputs are serialized again after decoding to detect an omission even when the chosen action has not changed. An unfinished impulse is excluded just as in the in-process planner copy.

The writer is bounded to 256 records, 256 KiB per record and 4 MiB in total. Truncated, skipped, empty or corrupt captures do not pass complete verification. The header distinguishes synthetic inputs (0), partial historical reconstructions (1) and private client data (2). Treat the origin as recorded metadata, not proof of provenance by itself. Integrity checks are for accidental damage. Only consume files you trust.

## Offline build

In the SkulPilot directory use a C# compiler with the .NET Framework libraries. Only the files listed here are needed. The system under test has csc.exe in the Framework64 v4.0.30319 folder.

```powershell
$shared = @(
  "src/MotionFeedback.cs", "src/MotionWorld.cs", "src/ReachEvidence.cs",
  "src/HandoffFeedback.cs", "src/ContactPlanner.cs", "src/RouteCheckpoint.cs"
)
$reader = $shared + @("tests/ReadRouteCheckpoint.cs")
csc.exe /nologo /optimize+ /nowarn:0649 /out:reader.exe @reader
csc.exe /nologo /optimize+ /nowarn:0649 /main:CheckRouteSnapshot /out:check.exe @reader tests/CheckRouteSnapshot.cs
.\check.exe examples.bin
.\reader.exe examples.bin 0
```

Use a fresh output file for each synthetic run. The reader returns 0 for a complete internally consistent replay, 1 for rejection and 2 for empty or partial coverage. To verify a genuine, separately authorized isolated run, use the following additional check with a locally built reader.

```powershell
python -B tests/audit_route_inputs.py ./reader.exe <episode-directory> <new-json-output>
```

This requires route_pair.tsv, steering.tsv, actions.bin and solve-inputs.bin from the same interrupted or completed observation. Check the independent launch and progress receipts separately. A matched alternate calculation tells us which plan was proposed, not what would have happened had the alternate been executed.

## Rebuilding older evidence

HistoricalSolve.cs can be compiled with the five motion classes excluding RouteCheckpoint.cs. Pass the old trajectory folder and a tab-separated file containing only tick, room, from, goal, goalX, x and y. It estimates the movement profile from earlier observations. The following scripts generate additional, temporary C# test drivers in fresh files.

- restore_observed_prefix.py adds a comparison using earlier recorded solver visits and the original geometric exposure cost. It is an approximation when the raw trace did not record all inputs.
- quote_variants.py uses that generated source and the registered traversal model, producing a new source and numeric weights file. Compile the source with TransitModel.cs and the five motion classes. Pass the trajectory directory, query table, category, speed and either the numeric data or off. The three category states and the speeds 3.6, 5 and 8 are sensitivity settings. They do not reconstruct the actual hidden player inputs.
- observe_historical.py inserts the paired capture into one of these standalone test programs. Supply the new source and optionally a generated quote driver. Compile with RouteCheckpoint.cs too, and append the capture filename to the other arguments. All these files are permanently labeled 1, never 2.

The generator expects the reference layout and exact method boundaries. It stops on a source mismatch. No training, game launch, process inspection or raw private evidence is part of this release.
