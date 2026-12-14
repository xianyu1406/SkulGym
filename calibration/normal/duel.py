"""Ground duel control using live anticipation phases and swept distances.
Data basis: reports-normal/encounters/n05/1/29-twins01. No positions or
episode-time sequences are stored. Staggered attacks are handled independently.
"""

from terrain import entities, axis, sign, side
from journey import cmd
import math

TWINS = ("LeianaShortHair", "LeianaLongHair")


def crossing(dx, face, speed):
    return max(0, (-dx * face - 2.32) / speed)


def threats(s, pool, calibrated=False, late_lift=False):
    alerts = []
    for a in pool:
        c = a["clip"] or ""
        age = a["age"]
        if age is None or not math.isfinite(age):
            continue
        dx, dy = a["dx"], a["dy"]
        front = -dx * a["face"]
        transformed = calibrated and a["kind"] == "AwakenLeiana"

        def signal(eta, kind, weight=1):
            if -1.8 <= eta <= 42:
                alerts.append(
                    dict(
                        uid=a["uid"],
                        role=kind,
                        eta=round(max(0, eta)),
                        dx=round(dx, 3),
                        priority=weight,
                        face=int(a["face"]),
                    )
                )

        if c == "Meteor_Ground2_Ready" and front >= -1.7:
            signal(
                (30 if transformed else 24) * (1 - age)
                + crossing(dx, a["face"], 3.45 if transformed else 0.46),
                "sweep",
                2,
            )
        elif c == "Meteor_Ground_Ready" and -1.55 <= front < 11:
            signal(30 * (1 - age) + crossing(dx, a["face"], 0.41), "sweep", 2)
        elif c == "TwinMeteor_Attack":
            # The observed simultaneous descent lasts approximately 13 frames;
            # contact can also start at launch when the player is airborne.
            if dy < 1.75 and abs(dx) < 3.75:
                signal(0, "double", 3)
            else:
                signal(11 - 600 * age, "double", 3)
        elif not c and a["immune"] and dy > 0 and age > 0.4:
            # A higher player can intersect the diagonal at its onset.
            margin = 61 if calibrated else 62 if not s["grounded"] and abs(dx) < 5.85 else 72
            signal(margin - age * 60, "double", 3)
        elif c == "Meteor_Attack":
            if dy > 1.44 and abs(dx) < 3.3:
                signal(0, "drop", 2)
            elif front > -0.53 and -3.45 < dy < 1.5:
                signal(crossing(dx, a["face"], 0.48), "sweep", 2)
        elif c == "GoldMeteor_Ready" and abs(dx) < 2.76:
            signal((16 if transformed and dy > 5.7 else 24) * (1 - age) + 2, "gold", 2)
        elif c == "GoldMeteor_Attack" and abs(dx) < 2.62 and dy > -0.54:
            signal(3 - age * 60, "gold", 2)
        elif c == "Meteor_Ready" and abs(dx) < 6.23:
            signal(36 * (1 - min(1.0, age)) + 3, "drop", 2)
        elif (
            transformed
            and late_lift
            and c in ("RisingPierce_Ready", "RisingPierce")
            and abs(dx) < 5.8
        ):
            # The same clip name has a different speed after transformation.
            # Recorded contacts came 30 inputs into the 42-input animation.
            eta = 30 * (1 - age) + 31 if c == "RisingPierce_Ready" else 30 - 42 * age
            signal(eta, "lift_delayed", 4)
        elif c == "RisingPierce_Ready" and abs(dx) < 5.75:
            signal((30 if transformed else 69) * (1 - age) + (1 if transformed else 4), "lift", 2)
        elif c == "RisingPierce" and abs(dx) < 4.9 and age < 0.072:
            signal(4 - 120 * age, "lift", 2)
        elif c == "DimensionPierce_Attack":
            signal(45 - age * 60, "rift", 3)
        elif c == "HomingPierce_Ready":
            signal(50 * (1 - age) + min(12, 1.6 * abs(dx)), "seek")
        elif c == "HomingPierce":
            for u in (2, 35, 68):
                signal(u - 90 * age + min(10, 1.3 * abs(dx)), "seek")
        elif c == "Rush_Ready" and -1.65 < front < 3.95:
            signal((22 if transformed else 30) * (1 - age), "rush", 2)
        elif c == "RushC" and transformed:
            # The awakened finishing slash is delayed to the end of the
            # longer clip. The normal triple-strike cadence no longer holds.
            signal(109 * (1 - age), "rift_tail", 4)
        elif c == "Meteor_Ground_Landing" and transformed:
            for n, when in enumerate((70, 107)):
                signal(when - 150 * age, "echo" + str(n), 3)
        elif c == "RushC" and -1.61 < front < 4.20:
            for pulse in (10, 21):
                signal(pulse - age * 32.4, "rush_last")
        # Unmeasured later phases use only a consistent, observed windup.
        elif c.lower().endswith("_ready") and age > 0.73 and abs(dx) < 5.4:
            signal((1 - age) * 40, "anticipate")
    ids = {a["uid"] for a in pool}
    for o in s["orbs"]:
        if o["src"] not in ids:
            continue
        x = o["x"] - s["footX"]
        y = o["y"] - s["footY"] - 0.46
        vx = o["vx"] - s["vx"] / 60
        vy = o["vy"] - s["vy"] / 60
        if abs(x) > 11.5 or abs(y) > 7.5:
            continue
        speed = vx * vx + vy * vy
        lead = -(vx * x + vy * y) / max(0.001, speed)
        if not (0 <= lead <= 19 and math.hypot(x + lead * vx, y + lead * vy) < 1.54):
            continue
        alerts.append(
            dict(
                uid=o["src"],
                role="shot",
                eta=round(max(0, lead - 2)),
                dx=round(x, 3),
                priority=2,
                face=sign(vx),
            )
        )
    return sorted(alerts, key=lambda q: (q["eta"], -q["priority"]))


def low_front(s, rivals):
    """The gold landing produces two accelerating ground waves. Estimate
    time until the leading edge, with the expected speed as we turn back."""
    owners = {q["uid"] for q in rivals}
    found = []
    for shot in s["orbs"]:
        if shot["src"] not in owners or not shot["name"].startswith("Dark Golden Meteor"):
            continue
        dx = shot["x"] - s["footX"]
        dy = shot["y"] - s["footY"]
        speed = shot["vx"]
        if abs(shot["vy"]) > 0.036 or not -2.2 < dy < 0.69:
            continue
        if abs(dx) > 5.31 or dx * speed >= 0 or abs(speed) < 0.025:
            continue
        dt = max(0, abs(dx) - 1.44) / (abs(speed) * 1.44 + 0.077)
        if dt > 17:
            continue
        found.append(
            dict(
                uid=shot["src"],
                role="low_wave",
                eta=round(dt),
                dx=round(dx, 3),
                priority=4,
                face=sign(speed),
            )
        )
    return min(found, key=lambda q: q["eta"], default=None)


class Duel:
    def __init__(self, calibrated=False, airborne_echo=False, late_lift=False, low_wave=False):
        self.low_wave = low_wave
        self.last_wave = -100
        self.late_lift = late_lift
        self.extended = -100
        self.calibrated = calibrated
        self.airborne_echo = airborne_echo
        self.discharge = None
        self.crossing = False
        self.deadlines = {}
        self.found = False
        self.focus = None
        self.hold = -1
        self.last = -500
        self.cool = {}
        self.previous = {}
        self.floor = None
        self.last_skill = -500
        self.last_jump = -100
        self.started = {}
        self.action = ""
        self.seen = set()
        self.was_hidden = False
        self.retired = set()

    def retire(self, uid):
        self.focus = None
        self.retired.add(uid)

    def plan(self, s, t, agent):
        pool = entities(s)
        if any(q["kind"] in TWINS or q["kind"] == "AwakenLeiana" for q in pool):
            self.found = True
        if not self.found:
            return
        rivals = [
            q
            for q in pool
            if q["uid"] not in self.retired
            and q["hp"] > 0
            and (q["kind"].startswith("Leiana") or q["maxhp"] >= 1500)
        ]
        active = [q for q in rivals if q["kind"] == "AwakenLeiana"]
        if active:
            rivals = active
        if not rivals:
            return
        if s["grounded"]:
            self.floor = s["footY"]
        self.seen.update(q["uid"] for q in rivals)
        floor = s["footY"] if self.floor is None else self.floor

        def value(q):
            visible = q["y"] - floor
            return (
                65 * int(q["immune"])
                + 48 * int(visible > 1.5 and not q["clip"])
                + 10 * int(visible > 2.1)
                + abs(q["dx"])
                + 0.6 * abs(q["dy"])
                + q["hp"] / max(q["maxhp"], 1) * 2
                - 1.98 * int(self.focus == q["uid"])
            )

        a = min(rivals, key=value)
        self.focus = a["uid"]
        dx = a["dx"]
        dy = a["dy"]
        face = s["facing"]
        alert = threats(s, rivals, self.calibrated, self.late_lift)
        if self.calibrated:
            # Keep the impending region through a short loss of animation.
            for q in alert:
                if q["role"] in ("rift_tail", "echo0", "echo1", "double"):
                    self.deadlines[q["uid"], q["role"]] = (t + q["eta"], q)
            keys = {(u["uid"], u["role"]) for u in alert}
            for k, (due, h) in list(self.deadlines.items()):
                if due < t - 1 or k[0] not in {v["uid"] for v in rivals}:
                    self.deadlines.pop(k)
                    continue
                if k not in keys:
                    alert.append(h | dict(eta=max(0, due - t)))
            if self.discharge:
                moment, pos, actor = self.discharge
                if moment < t:
                    self.discharge = None
                elif abs(pos - s["footX"]) < 4.8:
                    alert.append(
                        dict(
                            role="aftershock",
                            uid=actor,
                            eta=moment - t,
                            dx=pos - s["footX"],
                            face=1,
                            priority=3,
                        )
                    )
            alert.sort(key=lambda u: (u["eta"], -u["priority"]))
        self.action = a["clip"]

        def choose(k, reason):
            return cmd(
                t,
                "boss",
                int(k),
                reason,
                slot=a["uid"],
                warning=alert,
                stage="boss",
                visible=[
                    [
                        r["uid"],
                        r["clip"],
                        r["age"] if r["age"] is not None and math.isfinite(r["age"]) else None,
                        r["hp"],
                    ]
                    for r in rivals
                ],
                interval=2 if alert or any(r["immune"] for r in rivals) else 4,
            )

        if (
            self.late_lift
            and not active
            and s["motionClip"] == "Dash"
            and s["dashReady"]
            and 10 <= t - self.last <= 15
            and t - self.extended > 27
        ):
            remaining = next(
                (
                    r
                    for r in rivals
                    if r["clip"] == "RisingPierce"
                    and r["age"] is not None
                    and 0.066 <= r["age"] < 0.103
                    and abs(r["dx"]) < 3.36
                    and abs(r["dy"]) < 1.45
                ),
                None,
            )
            if remaining:
                self.last = t
                self.extended = t
                self.hold = t + 13
                return choose(6 + axis(-remaining["dx"]), "protect_lift_tail")
        if s["motionClip"] == "Dash" and t - self.last < 13:
            return choose(0, "duel_evasion")
        if self.low_wave and active and s["motionClip"] != "Skill":
            wave = low_front(s, rivals)
            if wave and not any(q["role"] not in ("shot", "gold") and q["eta"] < 5 for q in alert):
                alert.insert(0, wave)
                can_jump = s["grounded"] or (not s["airJumpCount"] and s["vy"] < 3.5)
                if (
                    can_jump
                    and s["rays"][4] > 2.78
                    and t - self.last_wave >= 18
                    and t - self.last_jump >= 12
                    and (s["motionClip"] != "Dash" or t - self.last >= 15)
                ):
                    self.last_jump = self.last_wave = t
                    return choose(3 + axis(dx, 0.33), "cross_meteor_wave")
        if alert:
            urgent = [u for u in alert if t >= self.cool.get((u["uid"], u["role"]), -1)]
            if urgent:
                u = urgent[0]
                wait = u["eta"]
                k = u["role"]
                toward = sign(u["dx"]) if abs(u["dx"]) > 0.2 else -u["face"]
                if k in ("gold", "aftershock"):
                    toward = -toward
                if self.calibrated and k in ("double", "rift_tail"):
                    toward = sign(s["rays"][0] - s["rays"][8])
                if s["rays"][side(toward)] < 1.43:
                    toward = -toward
                available = s["dashReady"] and (s["motionClip"] != "Dash" or t - self.last >= 13)
                if (
                    k == "double"
                    and wait <= 10
                    and any(r["clip"] == "TwinMeteor_Attack" for r in rivals)
                ):
                    start = True
                else:
                    start = wait <= 5
                if self.airborne_echo and k in ("echo0", "echo1") and abs(dx) < 5.8:
                    # Two ground pulses are about 37 inputs apart. One dash
                    # at the first impact leaves no protection at the second.
                    # Jump above a measured ground hit; save dash for landing.
                    can_jump = s["grounded"] or (not s["airJumpCount"] and s["vy"] < 1.9)
                    if (
                        7 <= wait <= 16
                        and can_jump
                        and s["rays"][4] > 2.92
                        and t - self.last_jump >= 12
                    ):
                        self.last_jump = t
                        return choose(3 + axis(dx, 0.6), "vault_" + k)
                    if (
                        wait <= 10
                        and dy < -1.26
                        and s["vy"] > -4.2
                        and not (self.late_lift and k == "echo1" and available and wait <= 5)
                    ):
                        return choose(axis(dx, 0.55), "above_" + k)
                    if wait <= 16 and not available and not s["grounded"]:
                        return choose(axis(dx, 0.55), "buffer_" + k)
                if start and available and t - self.last >= 12:
                    self.last = t
                    self.cool[u["uid"], k] = t + (18 if k not in ("rush_last", "shot") else 11)
                    self.hold = t + 13
                    return choose(6 + axis(toward), "duel_" + k)
                if (
                    not available
                    and 8 <= wait <= 16
                    and t - self.last_jump > 32
                    and s["grounded"]
                    and s["rays"][4] > 3.7
                    and k in ("sweep", "rush", "gold", "drop", "seek", "rush_last", "lift_delayed")
                ):
                    self.last_jump = t
                    return choose(3 + axis(toward), "jump_" + k)
                if self.calibrated and k in ("double", "rift_tail", "echo0", "echo1", "aftershock"):
                    if (
                        not available
                        and 8 <= wait <= 15
                        and s["grounded"]
                        and t - self.last_jump > 31
                        and s["rays"][4] > 3.35
                    ):
                        self.last_jump = t
                        return choose(3 + axis(toward), "leap_" + k)
                    if 5 < wait <= 13 or k == "double" and 13 < wait < 24:
                        return choose(axis(toward), "spacing_" + k)
                if 4 < wait <= 11 and k not in ("double", "gold") and available:
                    return choose(axis(toward), "align_" + k)
        above = a["y"] - floor
        if (a["immune"] or above > 1.8 and not a["clip"]) and not any(
            not q["immune"] and q["y"] < floor + 1.56 for q in rivals
        ):
            # During a retreat avoid jumping at inactive, elevated bodies.
            # Measured side rays provide a moving estimate of local space.
            left, right = s["rays"][8], s["rays"][0]
            drift = axis(right - left, 7.4) if min(left, right) < 3.95 else 0
            return choose(drift, "await_descent")
        if a["clip"] in ("GoldMeteor_Jump", "GoldMeteor_Ready"):
            if abs(dx) < 2.25:
                step = -sign(dx) if abs(dx) > 0.18 else sign(s["rays"][0] - s["rays"][8])
                if s["rays"][side(step)] < 1.2:
                    step = -step
                return choose(axis(step), "leave_column")
            return choose(0, "beside_column")
        if s["motionClip"] == "Dash" and s["evasion"]:
            return choose(0, "hold_evasion")
        if s["motionClip"] == "Skill":
            return choose(0, "casting")
        if not s["grounded"]:
            if (
                abs(dx) < 1.6
                and abs(dy) < 1.34
                and not alert
                and dx * face > -0.2
                and not s["motionClip"]
            ):
                return choose(9 + axis(dx, 0.29), "duel_aerial")
            return choose(axis(dx, 0.43), "land_in_range")
        if above > 1.66:
            return choose(axis(dx, 2.1), "below_target")
        if abs(dx) > 0.33 and face * dx < 0:
            return choose(axis(dx), "turn_to_duel")
        if (
            s["skill1Ready"]
            and not s.get("hasLooseHead")
            and t - self.last_skill > 19
            and 0.25 < abs(dx) < 6.65
            and dx * face > 0
            and abs(dy) < 0.83
            and (not alert or alert[0]["eta"] > 28)
            and a["clip"] not in ("Dash", "Backstep", "RushA", "RushB", "RushC")
            and s["motionClip"] in ("", "AttackA", "AttackB")
        ):
            self.last_skill = t
            return choose(12 + axis(dx), "duel_throw")
        if abs(dx) < 1.53 and abs(dy) < 1.3:
            return choose(9 + axis(dx, 0.74), "duel_strike")
        return choose(axis(dx, 0.36), "duel_close")
