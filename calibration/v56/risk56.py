"""Causal, per-room risk. Only actual HP contacts can create a memory."""

from common56 import *
from math import hypot


def predict(s, n):
    return s["footX"] + s["vx"] * n / 60, s["footY"] + s["vy"] * n / 60 - n * (n + 1) / 180


class Memory:
    def __init__(self):
        self.points = []
        self.safe = []
        self.last = -10000
        self.last_action = -10000
        self.upper = []
        self.last_source = {}
        self.steering = 0
        self.until = 0

    def update(self, b, s, t, ledger, seen):
        self.points = [p for p in self.points if t - p[3] < 1050]
        for a in ledger["contacts"]:
            src = a["uid"]
            if not (src and a["damage"] > 0 and src not in seen and a["channel"] == "Ranged"):
                continue
            self.last = t
            self.last_source[src] = t
            if not b["grounded"] and b["vy"] > 0:
                self.upper = (self.upper + [(s["footX"], s["footY"], t)])[-10:]
            if b["grounded"] or b["vy"] >= 0:
                continue
            f = surface(s)
            if f is not None:
                self.points.append((s["footX"], s["footY"], f, t, a["damage"], src))
        if s["grounded"] and t - self.last > 24:
            p = (s["footX"], s["footY"], t)
            if not self.safe or hypot(p[0] - self.safe[-1][0], p[1] - self.safe[-1][1]) > 0.45:
                self.safe = (self.safe + [p])[-72:]

    def price(self, x, y, t):
        penalty = 0.0
        for px, py, f, when, hp, uid in self.points:
            if abs(y - f) > 0.63:
                continue
            confidence = max(0, 1 - (t - when) / 1050) * max(
                0.08, min(1.0, 1.52 - abs(x - px) * 0.30)
            )
            if any(abs(x - u) < 0.65 and abs(y - v) < 0.45 and j > when for u, v, j in self.safe):
                confidence *= 0.20
            penalty = max(penalty, confidence * hp)
        return penalty

    def warning(self, s, t):
        if not self.points or s["grounded"] or s["vy"] >= 0 or s["blocked"]:
            return []
        ground = surface(s)
        if ground is None:
            return []
        result = {}
        for x, y, f, when, hp, uid in reversed(self.points):
            if abs(ground - f) > 0.60 or t - when >= 1050:
                continue
            for n in range(1, 21):
                px, py = predict(s, n)
                if abs(y - py) > 0.60:
                    continue
                exposure = self.price(px, ground, t)
                mid = abs(py - y)
                if uid not in result or mid < result[uid]["dy"]:
                    result[uid] = dict(
                        uid=uid,
                        eta=n,
                        dy=round(mid, 4),
                        floor=round(ground, 3),
                        x=round(px, 3),
                        expected=round(exposure, 3),
                        age=t - when,
                    )
        return sorted(result.values(), key=lambda r: (r["eta"], -r["expected"]))

    def refuge(self, s, t, route, alert):
        x = s["footX"]
        f = alert["floor"]
        n = alert["eta"]
        can_jump = s["airJumpCount"] == 0
        reachable = n * 0.083 + (3.4 if s["dashReady"] else 0) + (2.3 if can_jump else 0)
        candidates = []
        for a, b, c, j, kind in getattr(route, "support", {}).values():
            if (
                c < 0.66
                or not f + 0.95 < b < s["footY"] + (2.25 if can_jump else 0.04)
                or abs(a - x) > reachable + 0.4
            ):
                continue
            if s["rays"][0 if a > x else 8] < abs(a - x) - 0.4:
                continue
            candidates.append(
                (
                    abs(x - a) + 0.26 * abs(b - s["footY"]) + 1.5 * (1 - c) + self.price(a, b, t),
                    a,
                    b,
                    kind,
                )
            )
        if candidates:
            _, a, b, k = min(candidates)
            return 1 if a < x else 2, abs(a - x), k
        options = []
        for sign in (-1, 1):
            distance = min(max(0, s["rays"][0 if sign > 0 else 8] - 0.34), reachable)
            cost = (
                self.price(x + sign * distance, f, t)
                + max(0, 1.8 - distance) * 3
                - 0.05 * sign * s["facing"]
            )
            options.append((cost, sign, distance))
        _, sign, dist = min(options)
        return (2 if sign > 0 else 1), dist, "uncertain"

    def choose(self, s, t, d, route, enabled):
        alerts = self.warning(s, t)
        cmd = d["code"]
        chosen = cmd
        reason = "monitor" if alerts else "none"
        # A committed route is left intact if there is no positive evidence of risk.
        if enabled and not s["blocked"] and d.get("defense") in ("none", "save_dash", None):
            # A recurring overhead contact is different from a floor hazard.
            # Only act on a witnessed ascending contact, and do not relaunch into it.
            overhead = [
                (u, v)
                for u, v, j in self.upper
                if 15 < t - j < 840 and abs(s["footX"] - u) < 1.0 and 0.55 < v - s["footY"] < 4.72
            ]
            if overhead and s["grounded"] and 3 <= cmd <= 5:
                x0 = overhead[-1][0]
                shift = 1 if s["footX"] >= x0 else -1
                if s["rays"][0 if shift > 0 else 8] > 1.35:
                    return (2 if shift > 0 else 1), "shift_takeoff", alerts
            if alerts and t - self.last > 16:
                q = alerts[0]
                eta = q["eta"]
                direction, dist, where = self.refuge(s, t, route, q)
                q.update(direction=direction, travel=round(dist, 3), support=where)
                if q["expected"] >= 0.75 and s["motionClip"] != "Dash":
                    if (
                        4 <= eta <= 16
                        and s["airJumpCount"] == 0
                        and s["rays"][4] > 1.6
                        and s["motionClip"] not in ("JumpAttack", "AttackA", "AttackB")
                        and t - self.last_action > 7
                    ):
                        chosen = direction + 3
                        reason = "delay_landing"
                    elif (
                        eta <= 11
                        and s["dashReady"]
                        and dist > 1.15
                        and t - self.last_action >= 10
                        and (where != "uncertain" or q["expected"] >= 2.7)
                    ):
                        chosen = direction + 6
                        reason = "cross_exposure"
                    elif dist > 0.42 and eta >= 3:
                        chosen = direction
                        reason = "air_correction"
                    if chosen != cmd:
                        self.steering = direction
                        self.until = t + 9
                        if 3 <= chosen <= 8:
                            self.last_action = t
                elif s["motionClip"] == "Dash" and 9 <= cmd <= 11 and eta <= 6:
                    chosen = 0
                    reason = "protect"
            elif not s["grounded"] and t < self.until and s["motionClip"] != "Dash" and cmd <= 2:
                chosen = self.steering
                reason = "stick"
            elif s["grounded"] and 3 <= cmd <= 5 and self.points:
                dest = (d.get("path") or {}).get("aim")
                if dest and self.price(dest[0], dest[1], t) > 2:
                    x = s["footX"]
                    safer = [
                        (abs(a - dest[0]), a)
                        for a, y, _, _, _ in route.support.values()
                        if abs(y - dest[1]) < 1
                        and abs(a - x) < 4
                        and self.price(a, y, t) < 1
                        and abs(a - x) > 0.5
                    ]
                    if safer:
                        chosen = 5 if min(safer)[1] > x else 4
                        reason = "avoid_launch"
        return int(chosen), reason, alerts
