"""Reserve cancellable actions in observed windups and bound ledge exposure."""

from terrain import *


class Restraint:
    def __init__(self):
        self.short = -999
        self.end = -999
        self.last_leap = -999
        self.edge = 0

    def pick(self, s, t, d, policy, prior):
        code, reason, eta, impact = prior
        if d.get("task") != "fight":
            return prior
        danger = d.get("proactive", [])
        n = policy.g.current
        x = s["footX"]
        f = s["facing"]
        ground = s["grounded"]
        if t - self.short == 4 and s["motionClip"] == "Dash" and t >= self.end:
            return 9, "cancel_on_ledge", eta, True
        if t - self.short < 12 and s["motionClip"] == "Dash":
            if t < self.end:
                return 0, "short_guard", eta, True
            return 9, "cancel_on_ledge", eta, True
        if reason in (
            "animation_guard",
            "evade",
            "hold",
            "complete_evasion",
            "intercept_hold",
            "vertical_guard",
        ):
            return prior
        nearby = [
            v for v in entities(s) if abs(v["dx"]) < 5.5 and abs(v["dy"]) < 2.52 and not v["immune"]
        ]
        earliest = min((signal["eta"] for signal in danger), default=40)
        pre = any(a["clip"].endswith("_Ready") and a["age"] > 0.54 for a in nearby)
        outgoing = any(
            o["src"] != s["playerId"]
            and abs(o["x"] - x) < 5.0
            and abs(o["y"] - s["footY"]) < 2.35
            and (o["x"] - x) * o["vx"] < 0
            for o in s["orbs"]
        )
        inactive = not s["dashReady"] or s["motionClip"] == "Dash"
        risk = pre or earliest <= 22 or outgoing
        if 12 <= code <= 14 and risk:
            a = min(nearby, key=lambda q: abs(q["dx"]) + abs(q["dy"]), default=None)
            alternative = (
                0
                if a is None
                else (9 + axis(a["dx"], 0.65) if abs(a["dx"]) < 1.55 else axis(a["dx"]))
            )
            return alternative, "reserve_cast", eta, impact
        if risk and 6 <= code <= 8 and not impact:
            return code % 3, "reserve_second", eta, impact
        if not n or not ground:
            return prior
        safe = lambda k: n.inside(x + 2.7 * k, -0.08) and policy.g.price(x + 2.7 * k, n.y, t) < 2
        restricted = not (safe(1) or safe(-1))
        if not restricted:
            return prior
        if 0 <= earliest <= 4 and not inactive and s["motionClip"] != "Skill":
            # On an isolated narrow platform, a full dash overshoots. Only issue
            # this option when its first four frames have observed clearance.
            if n.inside(x + f * 1.15, -0.06):
                self.short = t
                self.end = t + min(7, earliest + 1)
                return (8 if f > 0 else 7), "partial_dash", eta, True
        # Independent of the hazard label, attempt an earlier vertical escape
        # when both directions of a dash would run out of support.
        if pre and s["rays"][4] > 3.4 and t - self.last_leap > 60:
            active = [
                a
                for a in nearby
                if a["clip"].endswith("_Ready") and 0.84 < a["age"] < 1.1 and abs(a["dx"]) < 2.0
            ]
            if active:
                self.last_leap = t
                return 3, "early_lift", eta, True
        return prior
