"""Defend a long engagement from current animation phase and observed orbs."""

from terrain import *
from intervals import Hazards
from salvo import Volley
from disc_path import DiscSearch


class Interceptor:
    def __init__(self):
        self.hold = -1
        self.recent = {}
        self.records = []
        self.last_jump = -99
        self.chain = None
        self.vault = None
        self.recharge = -99
        self.bows = set()
        self.support = set()
        self.signal = {}
        self.volumes = Hazards()
        self.volley = Volley()
        self.disc_search = DiscSearch()
        self.clock = 0

    def layered(self, s, t, agent, alerts, d):
        if agent is None or not hasattr(agent, "stride"):
            return
        # Cover a later pulse with a second charge when actual receipt
        # shows the first charge ending before the measured contact.
        now = t - agent.stride.used
        later = [
            q
            for q in alerts
            if q[1]
            in ("expansion", "flash", "swing", "counter", "ranged_swing", "delayed_shot", "arrow")
            and 0 <= q[0] <= 6
        ]
        if (
            later
            and s["motionClip"] == "Dash"
            and now >= 9
            and now <= 23
            and s["dashReady"]
            and now + later[0][0] >= 13
            and agent.stride.count == 1
            and t - self.recharge > 14
        ):
            self.recharge = t
            self.hold = t + 13
            self.recent[later[0][1]] = t
            return 6 + axis(later[0][2]), "burst_cover", later[0][0], True
        if (
            s["motionClip"] == "Dash"
            and now >= 12
            and now <= 23
            and s["dashReady"]
            and agent.stride.count == 1
        ):
            if any(q[1] == "pursuit" and 0 <= q[0] <= 4 for q in alerts) and any(
                p["name"].startswith(("SupportingThief_BigShuriken", "AdventurerThieBigShuriken"))
                and abs(p["x"] - s["footX"]) < 1.93
                and abs(p["y"] - s["footY"]) < 1.3
                for p in s["orbs"]
            ):
                self.hold = t + 13
                self.recharge = t
                return 6, "protect_returning_disc", 0, True
        if s["motionClip"] in ("Dash", "Skill"):
            return
        active = [
            v
            for v in s["orbs"]
            if v["src"] != s["playerId"] and v["name"].startswith("SupportingThief_BigShuriken")
        ]
        danger = any(
            q["clip"] == "BigShuriken_Ready"
            and q["age"] is not None
            and abs(q["dy"]) < 1.37
            and abs(q["dx"]) < 6.5
            and 8 <= 36 * (1 - q["age"]) + max(0, abs(q["dx"]) - 1.2) * 6 <= 23
            for q in entities(s)
        )
        for v in active:
            dx = v["x"] - s["footX"]
            dy = v["y"] - s["footY"] - 0.49
            if abs(dx) < 5.7 and -5.78 < dy < 1.4 and (dx * v["vx"] < 0 or abs(dx) < 2.9):
                danger = True
        blast = next(
            (
                u
                for u in alerts
                if u[1] == "expansion"
                and 18 <= u[0] <= 31
                and not s["dashReady"]
                and s["dashCd"] * 42 >= u[0] - 2
                and abs(u[2]) < 4.1
            ),
            None,
        )
        if s["grounded"] and self.vault and t - self.vault[0] > 6:
            self.vault = None
        if (danger or blast) and s["grounded"] and t - self.last_jump >= 12 and s["rays"][4] > 4.8:
            self.vault = (t, "low_pair" if danger else "blast")
            self.last_jump = t
            return 3, "rise_" + self.vault[1], 0, True
        if self.vault and not s["grounded"] and t - self.vault[0] <= 66:
            if (
                s["vy"] < 5.7
                and s["airJumpCount"] == 0
                and t - self.last_jump >= 9
                and s["rays"][4] > 2.75
            ):
                self.last_jump = t
                return 3, "extend_" + self.vault[1], 0, True
            if not later and (danger or t - self.vault[0] < 30):
                return 0, "above_" + self.vault[1], 0, True

    def ranged(self, s, t, units):
        alerts = []
        # A visible ranged windup can end before the delayed impact.
        # Bind the notification to that actor through the blank recovery.
        for u in units:
            uid = u["uid"]
            if uid in self.support:
                self.bows.discard(uid)
                self.signal.pop(uid, None)
                continue
            if u["clip"] in ("AttackB_Ready", "AttackB_Attack", "AttacKB_Loop") or any(
                q["src"] == uid and q["name"].startswith("Hunter_") for q in s["orbs"]
            ):
                self.bows.add(uid)
            if uid not in self.bows:
                continue
            age = u["age"]
            dx, dy = u["dx"], u["dy"]
            if u["clip"] == "AttackB_Attack" and age is not None:
                self.signal[uid] = (t + 29 - round(22.8 * age), dx)
            if uid in self.signal:
                end, prev = self.signal[uid]
                if end + 1 < t:
                    self.signal.pop(uid, None)
                elif abs(dx) < 13:
                    alerts.append((max(0, end - t), "delayed_shot", dx))
            if (
                u["clip"] == "AttackA"
                and age is not None
                and abs(dy) < 1.55
                and -dx * u["face"] > -0.95
                and age < 0.6
            ):
                eta = 37 - round(64.8 * age) + round(max(0, abs(dx) - 1.85) * 3)
                if 0 <= eta <= 31:
                    alerts.append((eta, "arrow", dx))
        for v in s["orbs"]:
            if v["src"] not in self.bows:
                continue
            x, y = v["x"] - s["footX"], v["y"] - s["footY"] - 0.48
            falling = v["name"].startswith("Hunter_ArrowRain")
            for h in range(17):
                rx = x + v["vx"] * h - s["vx"] / 60 * min(h, 6)
                ry = y + v["vy"] * h - s["vy"] / 60 * min(h, 6)
                if abs(rx) < (1.03 if falling else 1.24) and abs(ry) < 1.24:
                    alerts.append((h, "rain" if falling else "arrow", x))
                    break
        return alerts

    def observe(self, s, t):
        alerts = self.ranged(s, t, entities(s))
        for a in entities(s):
            if a["uid"] in self.support and a["clip"] in (
                "AttackD",
                "AttackB",
                "AttackB_Ready",
                "Casting",
            ):
                continue
            if a["maxhp"] < 300 or a["uid"] in self.bows or a["age"] is None:
                continue
            # Pre-translation animation. Norm. contact 0.538 across
            # four successive charges, 0.01344 per real control frame.
            if a["clip"] == "FlashCut" and a["age"] is not None and abs(a["dy"]) < 2.15:
                lead = round((0.538 - a["age"]) * 74.4)
                ray = -a["dx"] * a["face"]
                if 0 <= lead < 29 and (-1.36 <= ray <= 8.5 or lead <= 4 and abs(a["dx"]) < 8.5):
                    alerts.append((lead, "flash", a["dx"]))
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
            if b["src"] == s["playerId"] or b["src"] in self.bows:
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
        if getattr(actor, "options", {}).get("caster_pulse") and not getattr(actor, "echo", None):
            for q in entities(s):
                if q["clip"] != "Attack4(re)" or q["age"] is None:
                    continue
                # The same channel emits separate pulses. Estimate from its
                # observed normalized time, without querying skill timers.
                for when in (35, 77, 120):
                    delta = when - round(120 * q["age"])
                    if 0 <= delta <= 22 and abs(q["dx"]) < 13:
                        alerts.append((delta, "cast_pulse", q["dx"]))
                        break
            alerts.sort()
        d["intercept"] = alerts
        if actor and getattr(actor, "options", {}).get("disc_guard"):
            advanced = actor.options.get("archer_guard", False)
            override = self.volley.evade(s, t, d, alerts) if advanced else None
            if override is None:
                if actor.options.get("arc_search"):
                    override = self.disc_search.choose(s, t, d, actor, self.volumes, alerts)
                else:
                    override = self.volumes.cover(s, t, d, actor, alerts, not advanced)
            if override:
                return override
        if alerts and alerts[0][1] == "cast_pulse":
            delta, _, dx = alerts[0]
            if s["motionClip"] == "Dash" and actor.stride.protected:
                return 0, "protect_cast_pulse", delta, True
            if s["motionClip"] not in ("Dash", "Skill") and s["grounded"]:
                if 8 <= delta <= 14 and t - self.last_jump > 22 and s["rays"][4] > 3.5:
                    self.last_jump = t
                    return 3 + axis(dx), "lift_cast_pulse", delta, True
                if delta <= 6 and s["dashReady"]:
                    self.hold = t + 13
                    return 6 + axis(dx), "evade_cast_pulse", delta, True
        layered = self.layered(s, t, actor, alerts, d)
        if layered:
            return layered
        if t < self.hold and s["motionClip"] == "Dash":
            return 0, "intercept_hold", 0, True
        cmd = d["base"]
        # At late AttackA the first dash enters recovery before the next
        # overhead contact. Launch while there is still time to climb.
        for q in entities(s):
            if (
                q["maxhp"] < 300
                or q["hp"] < 1
                or not q["age"]
                or q["uid"] in self.bows
                or q["uid"] in self.support
            ):
                continue
            if self.chain and self.chain[0] == q["uid"] and t - self.chain[1] < 37:
                if q["clip"] not in ("AttackA", "AttackD", "AttackB", "AttackC"):
                    self.chain = None
                    continue
                if (
                    not s["grounded"]
                    and s["airJumpCount"] == 0
                    and t - self.last_jump >= 10
                    and s["vy"] < 6.9
                    and s["rays"][4] > 2.7
                    and q["dy"] > -3.65
                ):
                    self.last_jump = t
                    return 3, "lift_followup", 0, True
                if not s["grounded"] and q["dy"] < -0.7:
                    return 0, "hold_above_combo", 0, True
            if (
                q["clip"] == "AttackA"
                and 0.7 <= q["age"] <= 0.96
                and abs(q["dx"]) < 4.22
                and abs(q["dy"]) < 1.24
            ):
                if (
                    s["grounded"]
                    and s["rays"][4] > 4.9
                    and t - self.last_jump > 21
                    and not any(0 <= eta <= 5 and k == "flash" for eta, k, dx in alerts)
                ):
                    self.chain = (q["uid"], t)
                    self.last_jump = t
                    return 3, "anticipate_followup", 0, True
            if (
                q["clip"] == "AttackD"
                and q["age"] < 0.24
                and abs(q["dx"]) < 2.45
                and abs(q["dy"]) < 3.05
            ):
                if s["dashReady"] and s["motionClip"] != "Dash":
                    self.hold = t + 13
                    return 6 + axis(q["dx"]), "late_followup", 0, True
        # A broad sword wave stays close to its caster for several hits.
        # Crossing once and immediately returning allowed repeated contacts.
        # The caster fixes the horizontal direction when preparing this move.
        swords = [
            a
            for a in entities(s)
            if a["maxhp"] >= 300
            and a["age"] is not None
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
                    ready
                    and 0.65 <= a["age"] <= 1.01
                    and abs(a["dy"]) < 2.65
                    and abs(a["dx"]) < 2.8
                    and s["dashReady"]
                    and s["rays"][side(k)] > 1.88
                    and not s["grounded"]
                ):
                    self.hold = t + 13
                    return 6 + walk, "cross_windup", 0, True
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
