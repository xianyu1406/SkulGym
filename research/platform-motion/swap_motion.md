# Predicting a landing interruption from measured form changes

Start with the final action tape. Measure missing control coverage separately from a verified form transition. A form change can occur while movement is paused for combat. A readiness flag or the presence of a button alone cannot establish that the new actor took control.

- `request_history.py` counts changes between known adjacent requests. It separates time spent following a different support, time without a request, and requests separated by missing data. A change of platform does not prove a change of opponent.
- `air_handover.py` binds each rising edge to a command, a body, and a fixed support geometry. Verify input readback until first landing or interruption. Report actual signed displacement, time to first observed health loss and first return to an earlier platform.
- `anticipate_swap.py` fits motion from completed samples in the same episode. The incoming actor at decision time must come from a prior observation. An unconfirmed action cannot become a training example. Fit a scalar horizontal displacement in the facing direction and reproject it from the present position onto the destination. Compare ground-only, flight-only, combined, constant position and velocity on the same denominator.

Use `python -B -m unittest discover` in this folder. To evaluate a local instrumented episode, use an isolated Python process with this directory on the import path.

```python
from pathlib import Path
from air_handover import audit
from anticipate_swap import trace, aggregate

episode = Path("play-0001")
measurements = audit(episode)
transfer = trace(episode, measurements)
print(aggregate({"case01": transfer}))
```

The three required motion records are actions.bin, steering.tsv and graph.tsv. State snapshots in states.jsonl.gz are required for the past-only identity check. The tests use fabricated signals only. The aggregate screen reports a predeclared engineering criterion, which is meaningful only for an independently locked set of launches. Timing bounds, command masks, hull widths, and form identifiers belong to the game adapter. The projection predicts horizontal overlap at a horizon. Vertical velocity, invulnerability, recovery and loss of attack opportunities require independent measurements. Validate any changed gameplay with real game trials.
