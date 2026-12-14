"""Estimate impact time from visible opponent animation and distance.
The actor velocity alone is often zero during a lunge. Use measured displacement
over the action instead. Unknown timing does not veto the base controller.
"""

from terrain import entities, axis, side, sign


def travel(u):
    f = min(57.0, max(0.0, u)) / 59
    return 6.98 * (1 - (1 - f) ** 3)


def future(q, s):
    k = q["kind"]
    clip = q["clip"]
    if q["age"] is None:
        return
    dx = q["dx"]
    dy = q["dy"]
    front = -dx * q["face"]
    if abs(dy) > 1.25 or front < -0.42 or front > 13.2:
        return
    if k in ("CarleonArcher", "GoldManeArcher") and clip == "Attack":
        age = round(q["age"] * 120)
        if abs(dy) > 0.68 or front < 0.55 or age < 30:
            return
        # Muzzle offset and swept overlap from measured position at 60 Hz.
        delay = 60 - age + max(0.0, (front - 1.71) / 0.2833)
        if k == "GoldManeArcher" and delay < 0:
            delay = next((delay + d for d in (10, 20) if delay + d >= -1.0), -2.0)
        return ("line", round(delay), age)
    if k in ("CarleonManAtArms", "GoldManeManAtArms") and clip == "Tackle":
        age = round(q["age"] * 150)
        if age < 30 or age > 98 or front > 9.3:
            return
        start = max(0, age - 61)
        baseline = travel(start)
        # Sweep from first active frame, including the moving hit volume.
        for delay in range(max(0, 60 - age), 33):
            displacement = travel(age + delay - 61) - baseline
            if front < 1.79 + displacement:
                return ("charge", delay, age)


def projections(s):
    out = []
    for q in entities(s):
        row = future(q, s)
        if not row or row[1] < -1 or row[1] > 31:
            continue
        out.append(
            dict(
                uid=q["uid"],
                role=row[0],
                eta=row[1],
                age=row[2],
                dx=round(q["dx"], 3),
                dy=round(q["dy"], 3),
            )
        )
    return sorted(out, key=lambda q: q["eta"])


class Incoming:
    def __init__(self):
        self.shelter = -99
        self.last_jump = -99
        self.last = {}
        self.avoiding = False

    def choose(self, s, t, d, agent, prior):
        if d.get("task") != "fight" or s["blocked"]:
            return prior
        code, why, eta, impact = prior
        news = projections(s)
        if news:
            d["approaching"] = news
        clip = s["motionClip"]
        if self.avoiding and t < self.shelter and clip == "Dash":
            return 0, "through_impact", 0, True
        self.avoiding = False
        if not news:
            return prior
        if not s["grounded"] or clip == "Skill" or clip == "Dash":
            return prior
        next0 = news[0]
        mode, delay = next0["role"], next0["eta"]
        dx = next0["dx"]
        zone = agent.g.current
        if not zone:
            return prior
        if (
            6 <= code <= 8
            and why in ("evade", "animation_guard", "reverse_guard", "partial_dash")
            and delay <= 11
        ):
            if why != "partial_dash":
                self.avoiding = True
                self.shelter = t + min(13, max(5, delay + 3))
            return prior
        if impact or 0 < eta <= 8:
            return prior
        if t - self.last.get(next0["uid"], -150) < 24:
            return prior
        x = s["footX"]
        ways = []
        for k in (1, -1):
            dist = min(2.57, max(0, s["rays"][side(k)] - 0.36))
            if dist < 0.5:
                continue
            aim = x + k * dist
            risk = agent.g.price(aim, zone.y, t)
            if not zone.inside(aim, -0.08) or risk >= 3:
                continue
            cost = (
                risk * 2
                + 0.17 * abs(dx - k * dist)
                + 1.3 * (k * dx < 0)
                + 0.27 * (s["facing"] != k)
            )
            ways.append((cost, k))
        if delay <= 6 and s["dashReady"] and ways:
            chosen = min(ways)[1]
            self.shelter = t + min(13, max(7, delay + 5))
            self.avoiding = True
            self.last[next0["uid"]] = t
            return 6 + axis(chosen), "preempt_" + mode, max(0, delay), True
        remaining = round(s["dashCd"] * 42)
        if (
            (not ways or not s["dashReady"] and remaining >= delay - 1)
            and 5 <= delay <= 13
            and s["rays"][4] >= 3.7
            and t - self.last_jump > 32
        ):
            self.last_jump = t
            lead = 0 if abs(dx) < 1.86 or not zone.inside(x + sign(dx) * 2.47) else axis(dx)
            return 3 + lead, "rise_over_" + mode, delay, True
        if 1 <= delay <= 26 and 12 <= code <= 14:
            pool = entities(s)
            q = next((v for v in pool if v["uid"] == d.get("slot")), None)
            gap = dx if q is None else q["dx"]
            attack = abs(gap) < 1.59 and gap * s["facing"] > -0.15
            return (9 + axis(gap, 0.55) if attack else axis(gap)), "defer_for_" + mode, delay, False
        if 7 < delay < 29 and 6 <= code <= 8 and d.get("nav") in ("close_dash", "melee", "advance"):
            return (code % 3), "budget_for_" + mode, delay, False
        return prior
