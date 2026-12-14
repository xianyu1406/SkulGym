"""Role evidence and vertical offense for prolonged, flat arena fights.
No spawn layout, room keys, time schedule or future damage is consulted.
The existing encounter controller and defensive interrupt still run.
"""

from collections import defaultdict

from terrain import axis, entities, side, sign


def initial():
    return dict(
        blink=False, wind=False, regen=False, high=0, hover=False, paid=0.0, label="", duration=0
    )


class Pressure:
    def __init__(self, account_threat=False):
        self.evidence = defaultdict(initial)
        self.account_threat = account_threat
        self.exposure = defaultdict(float)
        self.effective = defaultdict(float)
        self.priority_since = -500
        self.claim = None
        self.productive = {}
        self.last_jump = -50
        self.last_throw = -90
        self.last_air = -50
        self.primary = None
        self.pursuit = False
        self.assignment = None
        self.casting = set()
        self.ground = None

    def observe(self, b, s, t, event):
        previous = {q["uid"]: q for q in entities(b)}
        live = entities(s)
        self.casting.clear()
        if self.account_threat:
            for u in list(self.exposure):
                self.exposure[u] *= 0.99964
            for r in event["ledger"]["contacts"]:
                self.exposure[r["uid"]] += (
                    r["damage"] + 0.56 * r["absorbed"] + 1.5 * int(r["evaded"])
                )
            for r in event.get("outgoing", ()):
                if r["origin"] != "unassigned":
                    self.effective[r["actor"]] += r["debit"]
                    if r["debit"] > 0:
                        self.productive[r["actor"]] = t
        if s["grounded"]:
            self.ground = s["footY"]
        restored = 0
        candidates = []
        for q in live:
            uid = q["uid"]
            a = self.evidence[uid]
            name = q["clip"]
            old = previous.get(uid)
            age = q["age"]
            a["blink"] |= name in ("Teleport_In", "Teleport_Out")
            a["wind"] |= name == "AttackA_Ready"
            a["label"] = name
            a["duration"] = a["duration"] + 1 if old and old["clip"] == name else 1
            if self.ground is not None:
                elev = q["y"] - self.ground
                if 1.59 < elev < 4.25 and abs(q["vy"]) < 0.35:
                    a["high"] = min(a["high"] + 1, 250)
                else:
                    a["high"] = max(0, a["high"] - 2)
                if a["high"] >= 44:
                    a["hover"] = True
                if a["high"] < 4 and abs(elev) < 0.7:
                    a["hover"] = False
            if old and q["maxhp"] == old["maxhp"]:
                net = q["hp"] - old["hp"]
                if net > max(12, q["maxhp"] * 0.035):
                    restored += net
                if (
                    name == "AttackD"
                    and old["clip"] == name
                    and age is not None
                    and old["age"] is not None
                ):
                    a["regen"] |= a["duration"] >= 9 and 0.0015 < age - old["age"] < 0.005
            if name in ("AttackD", "AttackB") and a["blink"]:
                candidates.append(uid)
            if self.medical(uid) and name in ("AttackD", "Casting", "AttackB_Ready", "AttackB"):
                self.casting.add(uid)
        if restored and len(candidates) == 1:
            p = self.evidence[candidates[0]]
            p["paid"] += restored
            p["regen"] = True

    def medical(self, uid):
        e = self.evidence[uid]
        return e["regen"] or (e["blink"] and e["wind"])

    def pick(self, s, t, pool, basic, previous):
        self.primary = None
        self.pursuit = False
        self.assignment = None
        pick, rows = basic
        if not pool:
            return basic
        support = [q for q in pool if self.medical(q["uid"]) and q["hp"] > 0]
        high = any(self.evidence[q["uid"]]["hover"] for q in pool)
        if not support and not high:
            self.claim = None
            return basic
        collective = sum(self.exposure[u["uid"]] for u in pool)
        for q, r in zip(pool, rows, strict=True):
            uid = q["uid"]
            ev = self.evidence[uid]
            distance = abs(q["dx"]) + 0.48 * abs(q["dy"])
            melee = float(abs(q["dx"]) < 1.78 and abs(q["dy"]) < 1.19)
            value = (
                -6.5 * distance
                - 32 * q["hp"] / max(1, q["maxhp"])
                + 57 * melee
                + 25 * (uid == previous)
            )
            if self.medical(uid):
                value += 241 + 93 * (uid in self.casting) + min(60, ev["paid"] / 30)
            elif ev["hover"]:
                value -= 60 if len(pool) > 1 else 0
            if self.account_threat and not support and len(pool) > 1:
                # Use observed recent exposure, never a class-derived attack
                # schedule. Avoid abandoning an already low, reachable target.
                share = self.exposure[uid] / (collective + 18)
                attack_fraction = self.effective[uid] / max(1.0, self.effective[uid] + q["hp"])
                scale = 1 - min(1.0, max(0.0, attack_fraction - 0.60) * 2)
                value += 205 * share * scale + 82 * max(0.0, attack_fraction - 0.44)
                r["pressure_share"] = round(share, 4)
            if q["hp"] < 100 and distance < 2.4:
                value += 67
            if q["immune"]:
                value -= 90 if self.medical(uid) else 182
            if q["hp"] < 1:
                value -= 500
            r["base_value"] = r["value"]
            r.update(
                value=round(value, 2),
                support=bool(self.medical(uid)),
                observed_refill=round(ev["paid"], 2),
                elevated=ev["hover"],
            )
        chosen = max(range(len(pool)), key=lambda k: rows[k]["value"])
        if self.account_threat and not support and high:
            current = next(
                (j for j, q in enumerate(pool) if q["uid"] == self.claim and q["hp"] > 0), None
            )
            if current is not None and current != chosen:
                old = pool[current]
                new = pool[chosen]
                productive = t - self.productive.get(self.claim, -999) < 135
                opportunity = (
                    new["hp"] < 92
                    and abs(new["dx"]) < 1.5
                    and abs(new["dy"]) < 1.31
                    and not new["immune"]
                )
                if (
                    not opportunity
                    and not old["immune"]
                    and (
                        t - self.priority_since < 156
                        or (productive and t - self.priority_since < 460)
                    )
                ):
                    chosen = current
                    rows[current]["retained"] = True
            if pool[chosen]["uid"] != self.claim:
                self.claim = pool[chosen]["uid"]
                self.priority_since = t
        else:
            self.claim = None
        target = pool[chosen]
        self.primary = target["uid"]
        self.pursuit = self.medical(self.primary)
        self.assignment = dict(
            chase_healer=self.pursuit,
            hover=self.evidence[self.primary]["hover"],
            casting=self.primary in self.casting,
            changed=chosen != pick,
        )
        return chosen, rows

    def propose(self, s, t, d, agent):
        if not self.primary or d.get("slot") != self.primary or d["task"] != "fight":
            return
        target = next((q for q in entities(s) if q["uid"] == self.primary), None)
        if not target:
            return
        d["role_pressure"] = self.assignment
        clip = s["motionClip"]
        dx, dy = target["dx"], target["dy"]
        delta = dx + min(1.3, max(-1.3, target["vx"] * 0.085))
        k = sign(delta)
        facing = delta * s["facing"] > -0.22
        if clip in ("Skill", "Dash"):
            return
        # A steady elevated target cannot be hit from below by a standing
        # normal attack. Match the projected bottom of the observed hurtbox.
        if self.evidence[target["uid"]]["hover"]:
            if s["grounded"] and dy > 1.42:
                if abs(delta) > 2.30:
                    return axis(delta), "track_air_caster"
                if t - self.last_jump >= 12 and s["rays"][4] > dy + 0.90:
                    self.last_jump = t
                    return 3 + axis(delta, 0.43), "rise_to_caster"
                return axis(delta, 0.26), "face_air_caster"
            if not s["grounded"]:
                relative = dy - (s["vy"] * 5 / 60 - 5 * 6 / 180)
                if not facing and abs(delta) > 0.50:
                    return axis(delta), "turn_air_caster"
                if (
                    s.get("skill1Ready", agent.shot_ready)
                    and not s.get("hasLooseHead", agent.loose)
                    and t - self.last_throw > 19
                    and -0.58 < dy < 0.88
                    and (
                        (0.42 < abs(delta) < 5.6)
                        or (
                            getattr(agent, "options", {}).get("air_link")
                            and abs(delta) <= 0.42
                            and facing
                            and dy > -0.48
                            and dy < 0.74
                            and s["vy"] > -8.4
                            and (
                                not clip
                                or clip == "JumpAttack"
                                and s["motionTime"] is not None
                                and s["motionTime"] > 0.25
                            )
                        )
                    )
                    and facing
                    and not target["immune"]
                ):
                    self.last_throw = t
                    return 12 + axis(delta), "air_throw"
                if (
                    -1.91 < relative < 1.11
                    and abs(delta) < 1.64
                    and facing
                    and t - self.last_air > 8
                    and not target["immune"]
                ):
                    self.last_air = t
                    return 9 + axis(delta, 0.6), "air_connect"
                if (
                    s["vy"] < 1
                    and not s["airJumpCount"]
                    and t - self.last_jump >= 13
                    and dy > -0.75
                    and s["rays"][4] > 2.6
                    and abs(dx) < 2.44
                ):
                    self.last_jump = t
                    return 3 + axis(delta, 0.41), "extend_air_pressure"
                return axis(delta, 0.45), "match_altitude"
        if self.pursuit and abs(dy) < 1.45:
            if abs(dx) > 2.22 and s["rays"][side(k)] > min(abs(dx) - 0.21, 1.6):
                if (
                    s.get("skill1Ready", agent.shot_ready)
                    and not s.get("hasLooseHead", agent.loose)
                    and 0.8 < abs(dx) < 6.4
                    and facing
                    and abs(dy) < 0.81
                    and t - self.last_throw > 21
                    and not target["immune"]
                ):
                    self.last_throw = t
                    return 12 + axis(dx), "interrupt_cast"
                return axis(delta), "pursue_support"
            if (
                facing
                and abs(dx) < 1.45
                and not target["immune"]
                and s["grounded"]
                and d["base"] not in (12, 13, 14)
            ):
                return 9 + axis(dx, 0.67), "hold_pressure"

    def close(self, s, t, d, a, vote):
        if getattr(a, "options", {}).get("close_distance") and getattr(a, "group_combat", False):
            burst = approach_on_flat(s, t, d, a, vote)
            if burst:
                return burst
        # The standard defensive arbiter may interrupt pressure at any time.
        if (
            not self.pursuit
            or d["nav"] != "pursue_support"
            or vote[3]
            or d.get("intercept")
            or vote[0] not in (1, 2)
            or not s["grounded"]
            or not s["dashReady"]
            or s["motionClip"]
            or t - a.stride.used < 44
            or not a.g.current
        ):
            return vote
        q = next((x for x in entities(s) if x["uid"] == self.primary), None)
        if not q or abs(q["dx"]) < 5.0:
            return vote
        k = sign(q["dx"])
        if (
            a.stride.heading == k
            and s["rays"][side(k)] > 3.22
            and a.g.current.inside(s["footX"] + k * 3, -0.3)
        ):
            return 6 + axis(k), "pursuit_dash", 0, False
        return vote


def approach_on_flat(s, t, d, agent, vote):
    """Spend a single charge only for a long verified gap. Never rescue
    a suppressed approach if it was already reserved for an incoming attack."""
    if (
        vote[1] not in ("preserve", "none")
        or vote[3]
        or vote[0] not in (1, 2)
        or d.get("intercept")
        or d.get("task") != "fight"
        or not s["grounded"]
        or s["blocked"]
        or s["motionClip"]
        or t - agent.stride.used < 61
        or not s["dashReady"]
        or not agent.g.current
    ):
        return
    way = vote[0] * 2 - 3
    if agent.stride.heading != way or s["rays"][side(way)] < 3.4:
        return
    goal = next((a for a in entities(s) if a["uid"] == d.get("slot")), None)
    if not goal or goal["dx"] * way < 5.85 or abs(goal["dy"]) > 1.13 or goal["immune"]:
        return
    if goal["clip"] and goal["clip"] not in ("Potion", "Teleport_Out", "Hit", "Idle"):
        return
    deck = agent.g.current
    end = s["footX"] + way * 2.7
    if deck.kind != 1 or not deck.inside(end, -0.55) or agent.g.price(end, deck.y, t) > 2.4:
        return
    if any(
        a["uid"] != goal["uid"]
        and -1.6 < a["dx"] * way < 4.8
        and abs(a["dy"]) < 2.5
        and a["hp"] >= 1
        for a in entities(s)
    ):
        return
    if any(
        p["src"] != s["playerId"] and abs(p["x"] - end) < 5.0 and abs(p["y"] - s["footY"]) < 3.7
        for p in s["orbs"]
    ):
        return
    if abs(s["vx"]) > 6.1:
        return
    d["bridged_distance"] = round(abs(goal["dx"]), 2)
    return 6 + axis(way), "close_safe_gap", 0, False
