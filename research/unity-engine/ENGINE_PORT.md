# Bounded original-engine channel

This interface accepts actions selected after a real game reset. It is a local development tool for previously prepared, supervised Unity replicas. It cannot start from the public source alone. The original game, user's local lab inventory and test receipts stay private. No model, strategist, route policy or indirect game controls are included. Native movement, collisions, enemies and results run in the game process.

## API

```python
from native_port import NativePort

# Supply valid masks from the local experiment. All actions are provided by the caller.
def replay(actions, case="tree"):
    with NativePort(case, limit=len(actions), wire="bin") as env:
        initial = env.reset_state
        while not env.done:
            batch = actions[env.frame:env.frame + 60]
            observed = env.step(batch)
            assert observed["frame"] == env.frame
    assert env.verified
    return initial, observed, env.summary
```

The example uses a preexisting list of actions. The game receives no tape before reset. For step-by-step feedback pass one integer to `env.step`. A packet contains at most 960 individual masks. It returns the final full state for that request, with no intermediate replies. The choice of packet size determines what the caller can observe. A premature natural end is recorded with the exact unused suffix. A deliberate caller exit remains distinct from a success, death or completed budget.

The context owns one fresh instance, never the user's running client. Only one context is admitted at a time. The guard reads the frozen source and profile identities, disk, commit, GPU and memory before admission and supervisor checks continue during execution. Application processes run at reduced priority. An interactive user should never be expected to supply an input fast enough to keep a session alive. The caller must be ready before reset. Waiting too long can invalidate a step and the API fails closed on a gap. The project STOP files are honored.

## Evidence contract

1. Keep a separate append-only request journal, per-frame actual masks and native state witnesses. The episode declared length and its realized number of updates are distinct.
2. Every packet has an absolute frame offset. Reject bad masks, stale packets and invalid sizes before advancing. The bridge binds one mask per real logic update and reports its last used index.
3. For binary validation, dual mode compares both message representations from one state before running independent wire trials. Numeric serialization is checked at the source field precision. The binary-only operational path retains all 368 fields.
4. Reopen the written request and the independent measured game trace. Check the end-of-frame callback count, update continuity, physical-step accounting, actor state, clocks, return order and process shutdown. Timing or replay verification failures do not create a valid performance sample.

`port_check.py` exercises short, mixed and complete live input streams in the private lab. `port_terminal.py` checks that a real terminal can interrupt a packet. The public tests for the input contract, timing accounting and admissibility require no game. Actual game behavior cannot be validated from aggregate numbers alone.

The goal of a low-latency transport is to preserve feedback. See [same-cadence measurements](FRAME_FEEDBACK.md). Reducing the number of observations is not a valid way to claim an engine speedup.
