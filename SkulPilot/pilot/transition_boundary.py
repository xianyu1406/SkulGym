"""Read only existing control-batch responses to select a research sampling endpoint."""
from __future__ import annotations


class TransitionBoundary:
    def __init__(self, phase):
        if phase not in ("early", "late"):
            raise ValueError("unknown boundary")
        self.phase = phase
        self.ready = False
        self.samples = []
        self.selected = None

    def observe(self, state):
        if self.selected is not None:
            raise ValueError("already selected")
        fields = ("frame", "room", "map", "blocked", "dialogue")
        row = {k: state[k] for k in fields}
        if not isinstance(row["map"], str) or any(type(row[k]) is not bool for k in ("blocked","dialogue")):
            raise ValueError("state format")
        previous = self.samples[-1] if self.samples else None
        if not previous and row["frame"] != 0:
            raise ValueError("missing start")
        if previous and row["frame"] != previous["frame"] + 360:
            raise ValueError("response clock")
        self.samples.append(row)
        active = (previous and row["frame"] >= 12000 and row["room"] == previous["room"]
                  and row["map"] and row["blocked"] and not row["dialogue"])
        changed = bool(active and row["map"] != previous["map"])
        sustained = bool(active and self.ready and row["map"] == previous["map"])
        self.ready = changed
        stop = changed if self.phase == "early" else sustained
        if stop:
            self.selected = row["frame"]
        return self.selected is not None

    def report(self):
        return dict(phase=self.phase, selected=self.selected, samples=self.samples)
