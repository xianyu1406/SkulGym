# Original-engine input and response tests

The single-step research channel accepts runtime input from a local process. It has no autonomous policy. These tools require the separate, licensed game, the private study environment and its frozen evidence for live use. The public checkout contains the independent arithmetic, research-side code and de-identified timing measurements. Never use a player's live installation or profile as a test directory.

## Offline checks

```
python -B -S wire_account.py matched-results/realtime-reply26.json
python -B -S -m unittest -q test_wire_account test_tape_packet
```

These check the number of packets, the effective command length, equal time denominators, balance between ordering conditions and consistency of the aggregate evidence. Full validation uses `packet_wire.py` with the private state responses and tick log.

## Local transport

A request contains one through 960 consecutive controller masks, with each 18-bit mask encoded in three little-endian bytes. It also carries the absolute index of the first requested frame. Every element is applied to a separate engine update. Opposing directions, malformed lengths, duplicate or stale ranges, missing suffixes and clock gaps are rejected. If an original ending interrupts a packet, count the unused tail separately. All requests go to the existing authenticated loopback connection.

- When the next action depends on the next observation, request an individual step.
- When several inputs have already been determined, send the complete ordered sequence. All intermediate engine logic and native callbacks remain active, but only the final state of that request is returned.
- Exact observation schedules matter. Reducing the response frequency changes a controller's information. It is never a valid control for a serialization comparison.

## Interpreting the measurements

Separate synchronized wall time, the measured native update window, gaps between successive windows and startup cost. Full-field response performance is an external feedback rate. It cannot establish a corresponding change in native Unity tick duration. The measured binary and text responses shared 368 fields and matched across 18,002 simultaneous comparisons. This establishes agreement for the measured observations, without making the same claim about other games or other state values.

The per-frame transfer study used two fixed action sequences and four independent starts per sequence and cadence. Cost differences are workload-specific. Held controls, applied controls, action success and task completion must be evaluated separately. No learned behavior or saved game was modified.
