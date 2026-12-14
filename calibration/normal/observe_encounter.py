"""Calibration controls used only for explicitly registered, isolated practice."""

from basech import entities
from journey import cmd
from terrain import sign, side, axis


class Observer:
    def __init__(self, kind):
        if kind not in ("observe", "spacing", "dodge"):
            raise ValueError(kind)
        self.kind = kind
        from giant import MotionHazard

        self.monitor = MotionHazard()
        self.touched = False
        self.last = None
        self.escape = None
        self.recognized = False

    def plan(self, s, t, pose):
        # Establish actual contact with a living opponent. Once a threat is present
        # the passive treatment relinquishes all combat input. Never a win policy.
        candidates = [a for a in entities(s) if a["hp"] > 0 and a["maxhp"] >= 1]
        if not candidates:
            if self.recognized:
                return cmd(t, "observe", 0, "between_actors")
            return None
        target = min(candidates, key=lambda a: abs(a["dx"]) + 0.4 * abs(a["dy"]))
        self.recognized = True
        if max(v["maxhp"] for v in candidates) > 400:
            return self.monitor.passive(s, t, self.kind)
        if self.kind == "observe":
            return cmd(t, "observe", 0, "observe_motion", slot=target["uid"])
        values = []
        for d in (-1, 1):
            free = s["rays"][side(d)]
            away = min(abs(q["dx"] - min(3.0, free) * d) + 0.33 * abs(q["dy"]) for q in candidates)
            score = away + 0.2 * min(6, free) - 4 * (free < 0.55)
            if self.escape == d:
                score += 0.6
            values.append((score, d))
        direction = max(values)[1]
        distance = abs(target["dx"])
        danger = bool(target.get("clip") and not target.get("stun"))
        if self.escape and s["rays"][side(self.escape)] > 0.9 and danger:
            direction = self.escape
        self.escape = direction if danger else None
        button = (
            axis(direction) if danger or distance < 4.0 or s["rays"][side(-direction)] < 1.1 else 0
        )
        role = "space"
        if (
            self.kind == "dodge"
            and danger
            and distance < 3.4
            and s["dashReady"]
            and s["motionClip"] != "Dash"
            and s["rays"][side(direction)] > 2.2
        ):
            button = 6 + axis(direction)
            role = "dodge"
        return cmd(t, "observe", button, role, slot=target["uid"], proximity=round(distance, 2))
