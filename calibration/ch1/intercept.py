"""Defend a long engagement from current animation phase and observed orbs."""

from terrain import *


class Interceptor:
    def __init__(self):
        self.hold = -1
        self.recent = {}
        self.records = []
        self.last_jump = -99

    def observe(self, s, t):
        alerts = []
        for a in entities(s):
            if a["maxhp"] < 300:
                continue
            if a["clip"] == "SwordEnergy_Ready" and abs(a["dx"]) < 5.5:
                alerts.append((18 - round(18 * a["age"]), "ranged_swing", a["dx"]))
            if a["clip"] == "Explosion_Loop":
                eta = 50 - round(a["age"] * 120)
                if -2 <= eta < 36 and abs(a["dx"]) < 4.6 and abs(a["dy"]) < 3.25:
                    alerts.append((eta, "expansion", a["dx"]))
            elif (
                a["clip"] in ("AttackA", "AttackB", "AttackC", "AttackD")
                and abs(a["dy"]) < 2.3
                and abs(a["dx"]) < 3.7
            ):
                trigger, duration = {
                    "AttackA": (41, 69),
                    "AttackB": (5, 60),
                    "AttackC": (15, 60),
                    "AttackD": (5, 33),
                }[a["clip"]]
                eta = trigger - round(a["age"] * duration)
                if -2 <= eta < 32:
                    alerts.append((eta, "swing", a["dx"]))
                elif a["clip"] == "AttackA" and a["age"] > 0.82:
                    alerts.append((round((1.0 - a["age"]) * 69) + 5, "follow", a["dx"]))
            if a["clip"] == "AttackD" and a["age"] > 0.62:
                alerts.append((round((1 - a["age"]) * 33) + 5, "counter", a["dx"]))
            if "Ready" in a["clip"] and abs(a["dx"]) < 4.2 and a["age"] > 0.5:
                alerts.append((21, "preparation", a["dx"]))
        for b in s["orbs"]:
            if b["src"] == s["playerId"]:
                continue
            x = b["x"] - s["footX"]
            y = b["y"] - s["footY"] - 0.42
            vx, vy = b["vx"], b["vy"]
            r = math.hypot(x, y)
            if r > 7:
                continue
            closing = -(vx * x + vy * y) / max(r, 0.001)
            if closing > 0.018 and (math.hypot(vx, vy) > 0.085 or r > 1.4) or r < 0.92:
                tt = (r - 0.85) / max(0.038, closing)
                if -6 < tt < 29:
                    alerts.append((round(max(0, tt)), "pursuit", x))
            elif r < 4.9:
                alerts.append((28, "visible", x))
        return sorted(alerts)

    def defend(self, s, t, d, actor):
        alerts = self.observe(s, t)
        d["intercept"] = alerts
        if t < self.hold and s["motionClip"] == "Dash":
            return 0, "intercept_hold", 0, True
        cmd = d["base"]
        # A broad sword wave stays close to its caster for several hits.
        # Crossing once and immediately returning allowed repeated contacts.
        # The caster fixes the horizontal direction when preparing this move.
        swords = [
            a
            for a in entities(s)
            if a["maxhp"] >= 300
            and a["clip"] in ("SwordEnergy_Ready", "SwordEnergy_Attack")
            and abs(a["dx"]) < 7.5
        ]
        if swords:
            a = min(swords, key=lambda q: abs(q["dx"]))
            ready = a["clip"] == "SwordEnergy_Ready"
            if ready or a["age"] < 0.34:
                k = -sign(a["face"])
                walk = 1 if k < 0 else 2
                if s["motionClip"] == "Dash":
                    return 0, "clear_sweep", 0, True
                if (
                    s["grounded"]
                    and s["rays"][4] > 2.8
                    and t - self.last_jump >= 8
                    and (ready or a["age"] < 0.13)
                ):
                    self.last_jump = t
                    return 3 + walk, "lift_sweep", 0, True
                if (
                    not s["grounded"]
                    and s["airJumpCount"] == 0
                    and s["vy"] < 3
                    and s["rays"][4] > 2.5
                    and t - self.last_jump >= 10
                ):
                    self.last_jump = t
                    return 3 + walk, "above_sweep", 0, True
                if not ready and s["grounded"] and s["dashReady"] and abs(a["dx"]) < 3.1:
                    self.hold = t + 14
                    return 6 + walk, "late_sweep", 0, True
                return (walk if -a["dx"] * k < 2.5 else 0), "cross_sweep", 0, False
        if alerts:
            eta, role, dx = alerts[0]
            ready = s["dashReady"] and s["motionClip"] != "Dash"
            if (
                role == "follow"
                and eta <= 16
                and not ready
                and s["grounded"]
                and t - self.last_jump > 26
            ):
                self.last_jump = t
                return (5 if dx > 0 else 4), "combo_jump", eta, True
            if (
                eta <= 8
                and role not in ("preparation", "visible")
                and self.recent.get(role, -99) < t - 12
            ):
                toward = sign(dx)
                if s["rays"][side(toward)] < 1.7:
                    toward = -toward
                if ready:
                    self.hold = t + 13
                    self.recent[role] = t
                    return (8 if toward > 0 else 7), "intercept_" + role, max(0, eta), True
                if (
                    t - self.last_jump > 18
                    and s["motionClip"] != "Dash"
                    and (s["grounded"] or s["airJumpCount"] == 0)
                ):
                    self.last_jump = t
                    return (5 if toward > 0 else 4), "jump_" + role, max(0, eta), True
            if 12 <= cmd <= 14:
                cmd = 9 if abs(dx) < 1.70 else (2 if dx > 0 else 1)
            if 6 <= cmd <= 8:
                cmd = 2 if dx > 0 else 1
            return cmd, "reserve_intercept" if cmd != d["base"] else "none", max(0, eta), False
        # The generic low policy tends to spend its only dash for short pursuit.
        if 6 <= cmd <= 8:
            cmd = cmd % 3
        return cmd, "preserve" if cmd != d["base"] else "none", 0, False
