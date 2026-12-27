"""Online forecasts of a physical response from confirmed action outcomes.

All labels are opaque. No map IDs, pose constants or game-specific button codes
enter this module. Use a new Estimator at the start of each independent run.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True, slots=True)
class Context:
    actor: str
    action: str
    age: int
    alternate: bool
    last_response: str

    def __post_init__(self):
        if (not self.actor or not isinstance(self.actor, str) or not isinstance(self.action, str)
                or type(self.age) is not int or self.age < 1 or type(self.alternate) is not bool
                or not isinstance(self.last_response, str)):
            raise ValueError("invalid context")


class Counts:
    __slots__ = ("yes", "no")

    def __init__(self):
        self.yes = self.no = 0.

    def predict(self, prior=.70):
        return (self.yes + 2*prior) / (self.yes + self.no + 2)

    def observe(self, label):
        self.yes = .92*self.yes + int(label)
        self.no = .92*self.no + int(not label)


def keys(c):
    # Merge one-step, two-three-step, four-seven-step, etc. durations.
    return ((), (c.action,), (c.action, c.actor),
            (c.action, c.alternate), (c.action, c.age.bit_length()-1),
            (c.action, c.last_response))


EXPERTS = ("pooled", "action", "actor", "alternate", "duration", "response")
METHODS = ("assume", "prior", "pooled", "nested", "mixture")


class Estimator:
    """Predict before updating. One pending evaluation per actor stream."""
    def __init__(self, share=.02):
        if not isfinite(share) or not 0 <= share <= 1:
            raise ValueError("share")
        self.share = float(share)
        self.weights = [1/len(EXPERTS)] * len(EXPERTS)
        self.tables = [{} for _ in EXPERTS]
        self.pending = None
        self.updated = 0

    def forecast(self, c: Context):
        if self.pending is not None:
            raise RuntimeError("resolve or censor previous action first")
        idx = keys(c)
        counts = [store.get(k) for store, k in zip(self.tables, idx, strict=True)]
        values = tuple(.70 if z is None else z.predict() for z in counts)
        # The previous controller regularizes within-action, within-actor
        # predictions toward the over-actor rate for the same action.
        nested = values[1] if counts[2] is None else counts[2].predict(values[1])
        mixture = sum(x*w for x, w in zip(values, self.weights, strict=True))
        self.pending = idx, values
        return dict(assume=1., prior=.70, pooled=values[0], nested=nested, mixture=mixture)

    def resolve(self, label: bool | None):
        if self.pending is None:
            raise RuntimeError("no pending action")
        if label is not None and type(label) is not bool:
            raise ValueError("use True, False, or None for censored responses")
        idx, values = self.pending
        self.pending = None
        if label is None:
            return
        posterior = [w*(p if label else 1-p) for p,w in zip(values,self.weights,strict=True)]
        evidence = sum(posterior)
        self.weights = [(1-self.share)*w/evidence+self.share/len(EXPERTS) for w in posterior]
        for store, k in zip(self.tables, idx, strict=True):
            if k not in store:
                store[k] = Counts()
            store[k].observe(label)
        self.updated += 1


def score(events, method, threshold=.2):
    """Evaluate only factual labels. A flag is never counted as a saved step."""
    if method not in METHODS or not isfinite(threshold) or not 0 <= threshold <= 1:
        raise ValueError("metric arguments")
    n = positive = flagged = false_alarm = delayed = unknown = 0
    squared = 0.
    for event in events:
        y = event["departed"]
        p = event["predictions"][method]
        if not isfinite(p) or not 0 <= p <= 1:
            raise ValueError("probability")
        if y is None:
            unknown += 1
            continue
        if type(y) is not bool:
            raise ValueError("physical label")
        n += 1
        positive += int(y)
        squared += (p-int(y))**2
        if p <= threshold:
            flagged += 1
            false_alarm += int(y)
            delayed += int(not y and event["later"] == "departed")
    return dict(n=n, unknown=unknown, departed=positive, stayed=n-positive,
                brier=squared/n if n else None, flags=flagged, caught=flagged-false_alarm,
                delayed=delayed, false= false_alarm, missed=n-positive-(flagged-false_alarm))
