"""Candidate second-charge use during dash recovery, measured in actual ticks."""

from terrain import side
from giant import Striker


class Relayed(Striker):
    def evade(self, s, t, direction):
        action = super().evade(s, t, direction)
        if action is not None:
            return action
        elapsed = t - self.last_dodge
        if not (
            s["motionClip"] == "Dash"
            and s["dashReady"]
            and not s.get("evasion")
            and 13 <= elapsed <= 24
        ):
            return
        waves = [k for k in self.alert if k[0] == "orb" and k[1] <= 6]
        if not waves:
            return
        self.cooldown["orb"] = t + 8
        self.last_dodge = t
        if s["rays"][side(direction)] < 1.24:
            direction = -direction
        return (8 if direction > 0 else 7), "extend_evasion"
