"""Evidence of progress and bounded escalation. No side effects or integrations."""

from dataclasses import dataclass
from typing import Hashable


@dataclass(frozen=True)
class Decision:
    action: str
    reason: str
    stagnant: int
    observations: int


class ProgressMonitor:
    """A monotonically increasing *verified* milestone is the progress measure.
    A request acknowledgement, activity counter or elapsed time alone is not
    a completed milestone. Escalation is advisory. No write access is assumed.
    """

    def __init__(self, threshold: int = 3):
        if type(threshold) is not int or threshold < 1:
            raise ValueError("invalid threshold")
        self.threshold = threshold
        self.reset()

    def reset(self):
        self.owner = None
        self.reached = 0
        self.stagnant = 0
        self.observations = 0
        self.last_tick = -1
        self.last_check = -1

    def observe(self, owner: Hashable, tick: int, verified: int) -> Decision:
        if (
            owner is None
            or type(tick) is not int
            or type(verified) is not int
            or min(tick, verified) < 0
        ):
            raise ValueError("invalid observation")
        if self.owner is not None and owner != self.owner:
            raise ValueError("new context requires reset")
        if tick <= self.last_tick:
            raise ValueError("duplicate or stale receipt")
        self.owner = owner
        self.last_tick = tick
        self.observations += 1
        if verified > self.reached:
            self.reached = verified
            self.stagnant = 0
            return Decision("advance", "verified change", 0, self.observations)
        self.stagnant += 1
        if self.stagnant >= self.threshold:
            return Decision("inspect", "no new milestone", self.stagnant, self.observations)
        return Decision("advance", "await evidence", self.stagnant, self.observations)

    def inspected(
        self, owner: Hashable, tick: int, state: str, *, may_repair: bool = False
    ) -> Decision:
        """Use a separate read receipt. A repair still needs caller authorization."""
        if (
            self.owner is None
            or owner != self.owner
            or type(tick) is not int
            or tick <= self.last_tick
        ):
            raise ValueError("wrong context or stale diagnostic")
        if state not in ("pending", "missing", "irreparable", "unknown"):
            raise ValueError("unrecognized diagnostic")
        self.last_tick = tick
        self.last_check = tick
        self.stagnant = 0
        decision = (
            "advance"
            if state == "pending"
            else "repair"
            if state == "missing" and may_repair is True
            else "escalate"
        )
        return Decision(decision, state, 0, self.observations)
