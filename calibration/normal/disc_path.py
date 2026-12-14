"""Compare feasible short continuations against returning projectile tracks.
This search is deterministic, causal and local; only the next input is used.
Direction is measured from the previous movement input, not assumed to
change on the same tick that starts a dash.
"""

import math
from functools import lru_cache
from pathlib import Path

from gap import CURVE
from terrain import axis, entities, read, side

HORIZON = 32
FORECAST = tuple(range(1, HORIZON + 1))
SHIFTS = tuple(float(sum(CURVE[:i])) for i in range(HORIZON + 30))


@lru_cache(maxsize=1)
def load():
    return read(Path(__file__).resolve().parents[2] / "configs/normal/arc01.json")


def distance(p, t):
    knots = p["position"]
    h = p["spacing"]
    j = min(len(knots) - 2, int(t // h))
    return knots[j] + (t / h - j) * (knots[j + 1] - knots[j])


def paths(active, gaps, t):
    model = load()
    output = []
    for uid, v in active.items():
        par = model.get(v["name"])
        if not par or abs(v["dx"]) > 10.8 or abs(v["dy"]) > 6.1:
            continue
        x0 = v["dx"]
        y0 = v["dy"]
        j = v["age"] - 1
        u, w = v["vx0"], v["vy0"]
        d0 = distance(par, j)
        rate = distance(par, j + 1) - d0
        good = (
            abs(math.hypot(u, w) - par["initial"]) < 0.014
            and math.hypot(rate * u - v["vx"], rate * w - v["vy"]) < 0.036
        )
        if good:
            xys = [
                (x0 + u * dt, y0 + w * dt) for dt in (distance(par, j + k) - d0 for k in FORECAST)
            ]
        else:
            xys = [(x0 + v["vx"] * k, y0 + v["vy"] * k) for k in FORECAST]
        output.append((uid, xys, max(1, gaps.get(uid, -80) + 6 - t), good))
    return output


def forecast_y(s, step, jump, hold):
    if hold and step <= hold:
        return 0.0
    j = max(0, step - hold)
    if jump:
        dy = 0.236 * j - 0.00555556 * j * (j - 1)
    elif s["grounded"]:
        return 0.0
    else:
        dy = (s["vy"] / 60 if not hold else 0) * j - 0.00555556 * j * (j + 1)
    return max(-max(0, s["rays"][12] - 0.46), min(max(0, s["rays"][4] - 0.65), dy))


def cost(s, tracked, kind, k, age, shielded):
    # Compare exposure before and immediately after the invincibility window.
    shift = kind == "dash"
    jump = kind == "jump"
    rolling = kind == "glide"
    hold = 24 if shift else max(0, 24 - age) if rolling else 0
    clear = 12 if shift else max(0, 12 - age) if rolling and shielded else 0
    speed = min(0.123, max(0.083, abs(s["vx"]) / 60))
    limit = max(0, s["rays"][side(k)] - 0.34)
    xx = []
    yy = []
    for j in FORECAST:
        length = (
            SHIFTS[j] if shift else SHIFTS[j + age] - SHIFTS[age] if rolling else min(j, 18) * speed
        )
        xx.append(k * min(limit, length))
        yy.append(forecast_y(s, j, jump, hold))
    risk = 0.0
    eta = HORIZON + 1
    nearest = 5.0
    first = None
    for uid, cloud, active, _fit in tracked:
        next_hit = active
        for j, ((x, y), dx, dy) in enumerate(zip(cloud, xx, yy, strict=True), 1):
            if j <= clear or j < next_hit:
                continue
            # Occupancy around avatar center. Give time for a command to take effect.
            sep = math.hypot((x - dx) / 1.32, (y - dy) / 1.42)
            nearest = min(nearest, sep)
            if sep > 1.0:
                continue
            if j < eta:
                eta = j
                first = uid
            weight = 1 - 0.021 * j
            risk += weight * (1.16 - min(0.50, 0.48 * sep))
            next_hit = j + 6
    return risk + 0.065 * max(0, 1.33 - nearest), eta, first


class DiscSearch:
    def __init__(self):
        self.last_jump = -99
        self.last_dash = -99

    def release(self, s, t, d, agent):
        if s["motionClip"] in ("Skill", "Dash"):
            return
        for q in entities(s):
            if q["clip"] != "BigShuriken_Ready" or q["age"] is None:
                continue
            wait = 37 - round(36 * q["age"])
            if not 0 <= wait <= 14:
                continue
            front = -q["dx"] * q["face"]
            if not -1.25 < front < 2.3:
                continue
            dy = q["dy"] - forecast_y(s, wait, False, 0)
            if abs(dy) > 1.47:
                continue
            d["release_warning"] = dict(
                eta=wait, source=q["uid"], dx=round(q["dx"], 2), dy=round(dy, 2)
            )
            if wait <= 5 and s["dashReady"] and t - self.last_dash >= 11:
                self.last_dash = t
                return 6 + axis(-q["face"]), "cover_first_contact", wait, True
            if (
                wait >= 7
                and (s["grounded"] or (s["airJumpCount"] == 0 and s["vy"] < 3.0))
                and s["rays"][4] > 3.15
                and t - self.last_jump >= 18
            ):
                self.last_jump = t
                return 3 + axis(-q["face"]), "avoid_disc_release", wait, True
            if 5 < wait <= 11:
                return axis(-q["face"]), "face_incoming_disc", wait, False

    def choose(self, s, t, d, agent, volumes, alerts):
        if getattr(agent, "options", {}).get("cast_disc") and not any(
            a[0] < 5 and a[1] in ("flash", "expansion", "swing") for a in alerts
        ):
            opening = self.release(s, t, d, agent)
            if opening:
                return opening
        if not volumes.tracks:
            return
        if any(
            eta <= 5 and kind in ("flash", "expansion", "swing", "ranged_swing")
            for eta, kind, _ in alerts
        ):
            return
        tracked = paths(volumes.tracks, volumes.gaps, t)
        if not tracked:
            return
        protected = agent.stride.protected
        grounded = bool(s["grounded"])
        dash = s["motionClip"] == "Dash"
        age = min(24, max(0, t - agent.stride.used))
        heading = agent.stride.heading or s["facing"] or 1
        intent = d["base"]
        direction = (1 if intent % 3 == 2 else -1 if intent % 3 == 1 else 0) if intent <= 5 else 0
        if dash and protected and age < 12:
            return 0, "retain_disc_immunity", 0, True
        current = "glide" if dash else "drift" if direction else "stand"
        raw = cost(s, tracked, current, heading if dash else direction, age, protected)
        first = raw[1]
        if not raw[2] or first > 21:
            return
        d["disc_risk"] = dict(
            contact=first,
            score=round(raw[0], 3),
            shot=raw[2],
            prior=d["base"],
            fitted=all(v[-1] for v in tracked),
            tracks=len(tracked),
        )
        if s["motionClip"] == "Skill":
            return
        candidates = []

        def consider(kind, k, fee):
            value, eta, _ = cost(s, tracked, kind, k, age, protected)
            # Prefer a trajectory with no close exposure. Tie-break modestly
            # toward the combat intent. One action is reconsidered next time.
            candidates.append((round(value + fee, 4), -eta, kind, k))

        if grounded:
            for k in (0, -1, 1):
                if k and s["rays"][side(k)] < 0.85:
                    continue
                if (
                    k
                    and agent.g.current
                    and not agent.g.current.inside(s["footX"] + k * 1.3, -0.13)
                ):
                    continue
                consider("walk", k, 0.085 + 0.045 * (k != direction))
        if (
            (grounded or (s["airJumpCount"] == 0 and s["vy"] < 2.8))
            and t - self.last_jump >= 12
            and s["rays"][4] > 2.90
        ):
            for k in (0, -1, 1):
                if k and s["rays"][side(k)] < 1.25:
                    continue
                consider("jump", k, 0.11 + 0.026 * (k != direction) + 0.04 * (first < 4))
        if s["dashReady"] and t - self.last_dash >= 9 and (not dash or age >= 10) and first <= 10:
            consider("dash", heading, 0.18 if first >= 5 else 0.085)
        if not candidates:
            return
        score, neg_eta, action, k = min(candidates)
        d["disc_risk"].update(option=action, price=score, dir=k, next=-neg_eta)
        if score + 0.01 >= raw[0]:
            return
        if action == "dash":
            self.last_dash = t
            return 6 + axis(k), "arc_cover", first, True
        if action == "jump":
            self.last_jump = t
            return 3 + axis(k), "arc_vault", first, True
        return axis(k), "arc_gap", first, True
