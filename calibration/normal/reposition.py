"""Shorten a long approach only if the observed loose head is already
beside a target on a verified, common, safe deck. Optional experiment.
"""

import math

from terrain import entities, side, sign


class ReturnStep:
    def __init__(self):
        self.pressed = -95
        self.prior = None
        self.stable = 0

    def sense(self, s):
        self.stable = 0 if not s.get("hasLooseHead") else self.stable
        if not s.get("hasLooseHead") or s.get("skill2") != "Rebone":
            self.prior = None
            self.stable = 0
            return
        point = s["looseX"], s["looseY"]
        if self.prior and math.dist(point, self.prior) < 0.085:
            self.stable += 1
        else:
            self.stable = 0
        self.prior = point

    def request(self, s, t, d, g):
        if (
            self.stable < 3
            or not s.get("skill2Ready")
            or not s["hasLooseHead"]
            or s["skill2"] != "Rebone"
            or s["blocked"]
            or s.get("dialogue")
            or d["task"] != "fight"
            or d.get("impact")
            or d.get("intercept")
            or d["code"] not in (1, 2)
            or s["motionClip"]
            or not s["grounded"]
            or t - self.pressed < 40
            or not g.current
        ):
            return d
        x = s["footX"]
        y = s["footY"]
        hx, hy = self.prior
        k = sign(hx - x)
        if not (
            4.45 < abs(hx - x) < 14.7
            and -0.12 < hy - y < 1.15
            and s["rays"][side(k)] > abs(hx - x) + 0.38
            and g.current.kind == 1
            and g.current.inside(hx, -0.88)
            and g.price(hx, y, t) < 1.55
        ):
            return d
        units = entities(s)
        target = next((q for q in units if q["uid"] == d.get("slot") and not q["immune"]), None)
        if not target or abs(target["x"] - hx) > 1.6 or abs(target["y"] - hy) > 1.75:
            return d
        effort = (abs(target["dx"]) - abs(target["x"] - hx)) / max(0.092, abs(s["vx"]) / 60) - 33
        if effort < 10:
            return d
        # A revive, blink or other game item is never substituted. The head
        # is present and its cooldown and visible position must still agree.
        for enemy in units:
            if abs(enemy["x"] - hx) > 3.75 or abs(enemy["y"] - hy) > 3:
                continue
            if enemy["clip"] not in ("", "Idle", "Hit", "Potion", "Casting"):
                return d
        for b in s["orbs"]:
            if b["src"] == s["playerId"]:
                continue
            for j in (0, 5, 12, 20, 28, 34):
                if abs(b["x"] + b["vx"] * j - hx) < 1.83 and abs(b["y"] + b["vy"] * j - hy) < 2.55:
                    return d
        self.pressed = t
        return d | dict(
            code=15,
            nav="recall_to_visible_target",
            old=d["code"],
            return_info=dict(
                range=round(hx - x, 3),
                height=round(hy - y, 3),
                age=self.stable,
                estimated_input_saving=round(effort, 2),
            ),
        )
