"""Short-horizon safety check on visible line projectiles and falling clusters.
The flight model uses measured first-order velocities for mage fireballs and
an uncertain column for stationary overhead casts. No unseen targets.
"""

from disc_path import SHIFTS, forecast_y
from terrain import axis, side, sign
from kinematic_line import acceleration, trajectory
from math import hypot


def lane(s, t, d, agent, base):
    overhead = [
        p
        for p in s["orbs"]
        if p["src"] != s["playerId"]
        and p["name"].startswith("IceCaerleon")
        and abs(p["vx"]) < 0.05
        and -0.20 < p["y"] - s["footY"] < 9.2
        and abs(p["x"] - s["footX"]) < 3.05
    ]
    if not overhead:
        return
    x, y = s["footX"], s["footY"]
    closest = min(overhead, key=lambda p: abs(p["x"] - x))
    cx = closest["x"]
    gap = x - cx
    column = [q for q in overhead if abs(q["x"] - cx) < 0.48]
    falling = min(p["vy"] for p in column) < -0.03
    value = base[0]
    intent = 0 if value >= 9 or value % 3 == 0 else sign(value % 3 - 1.5)
    if (len(column) < 2 and not falling) or (abs(gap) > 1.54 and gap * intent >= 0):
        return
    if abs(gap) > 2.21 and not 6 <= value <= 8:
        return
    d["cold_lane"] = dict(count=len(column), dx=round(gap, 2), falling=falling, old=value)
    if s["motionClip"] == "Skill" or (base[3] and 6 <= value <= 8):
        return
    if s["motionClip"] == "Dash":
        if agent.stride.protected:
            return 0, "cold_cover", 0, True
        return
    if abs(gap) > 1.24:
        if intent * gap < 0:
            return 0, "outside_cold_lane", 0, False
        return
    candidates = []
    for k in (-1, 1):
        travel = min(s["rays"][side(k)] - 0.32, 2.45)
        if travel < 0.72:
            continue
        end = x + k * travel
        below = [
            p
            for p in agent.g.nodes
            if p.kind in (1, 2) and p.inside(end, -0.22) and -0.24 <= y - p.y <= 4
        ]
        if not below:
            continue
        price = min(agent.g.price(end, p.y, t) for p in below)
        v = min(3.0, abs(end - cx)) + 0.3 * (k == intent) + 0.27 * (k * gap > 0) - min(3.0, price)
        candidates.append((v, k))
    if not candidates:
        return
    k = max(candidates)[1]
    if (
        falling
        and s["dashReady"]
        and agent.stride.heading == k
        and s["rays"][side(k)] > 2.82
        and min(p["y"] for p in column) - y < 3.3
    ):
        return 6 + axis(k), "cold_cross", 2, True
    return axis(k), "clear_cold_lane", 3, True


def direct(s, fitted=False):
    px, py = s["footX"], s["footY"] + 0.45
    for p in s["orbs"]:
        emitter = p["name"].startswith(
            (
                "LionStatueProjectile",
                "ArcherStatueProjectile",
                "GoldmaneArcherArrow",
                "CaerleonArcherArrow",
            )
        )
        accelerating = fitted and p["name"].startswith("CaerleonLowClassWizardProjectile")
        if p["src"] == s["playerId"] or not (
            emitter or accelerating or p["name"].startswith(("Mage_FireBall", "Mage_WorldOnFire"))
        ):
            continue
        dx = p["x"] - px
        dy = p["y"] - py
        vx = p["vx"]
        vy = p["vy"]
        if abs(dx) > 5.9 or abs(dy) > 6.6:
            continue
        if accelerating:
            if hypot(vx, vy) >= 0.0001:
                path = tuple(trajectory(vx, vy, acceleration(), 24))
                yield p["id"], dx, dy, vx, vy, 0.46, 0.69, path
            continue
        if abs(vx) + abs(vy) < 0.06:
            continue
        yield (
            p["id"],
            dx,
            dy,
            vx,
            vy,
            (0.79 if emitter else 0.54),
            (0.968 if emitter else 0.762),
            None,
        )


def exposure(s, shots, mode, k, age, protected):
    rolling = mode == "continue"
    jump = mode == "jump"
    burst = mode == "dash"
    hold = 24 if burst else max(0, 24 - age) if rolling else 0
    immune = 12 if burst else max(0, 12 - age) if rolling and protected else 0
    room = max(0, s["rays"][side(k)] - 0.32)
    hits = {}
    move = min(0.122, max(0.083, abs(s["vx"]) / 60))
    for t in range(1, 25):
        if t <= immune:
            continue
        if rolling:
            dx = SHIFTS[age + t] - SHIFTS[age]
        elif burst:
            dx = SHIFTS[t]
        else:
            dx = move * min(14, t)
        dx = min(room, dx) * k
        dy = forecast_y(s, t, jump, hold)
        for uid, x, y, u, v, rx, ry, path in shots:
            if uid in hits:
                continue
            dt = path[t - 1] if path else t
            if abs(x + u * dt - dx) < rx and abs(y + v * dt - dy) < ry:
                hits[uid] = t
    return sum(1.15 - 0.032 * j for j in hits.values()), min(hits.values(), default=99), hits


def avoid(s, t, d, agent, prior):
    if (
        not s["orbs"]
        or s["blocked"]
        or s["motionClip"] == "Skill"
        or d["task"] not in ("fight", "explore", "wave")
        or prior[0] >= 96
        or d.get("committed_drop")
        or "spring_transfer" in d
        or d.get("crossing")
        or d.get("floor_alert")
        and prior[3]
    ):
        return prior
    if prior[3] and 6 <= prior[0] <= 8:
        return prior
    fitted = getattr(agent, "options", {}).get("accelerating_cast", False)
    shots = list(direct(s, fitted))
    if not shots:
        return prior
    heading = agent.stride.heading or s["facing"]
    age = min(24, max(0, t - agent.stride.used))
    mode = "continue" if s["motionClip"] == "Dash" else "jump" if 3 <= prior[0] <= 5 else "drift"
    key = prior[0]
    k = heading if mode == "continue" else sign(key % 3 - 1.5) if 0 < key < 6 and key % 3 else 0
    if mode == "drift" and s["motionClip"] in ("AttackA", "AttackB"):
        k = 0
    shield = agent.stride.protected
    cost, eta, hits = exposure(s, shots, mode, k, age, shield)
    if not hits or eta > 13:
        return prior
    if shield and age < 11:
        return 0, "keep_ball_cover", eta, True
    options = []

    def compare(style, dir, fee):
        if getattr(agent, "envelope", "mid") != "mid":
            target = s["footX"] + dir * (
                2.68 if style == "dash" else 1.54 if style == "jump" else 0.87
            )
            deck = agent.g.current
            if not s["grounded"]:
                if (
                    not fitted
                    or d["task"] != "fight"
                    or abs(s["vy"]) > 15
                    or d.get("rim")
                    or d.get("shaft")
                    or d.get("return_ledge")
                ):
                    return
                # An uncommitted fight over continuous measured ground. Do
                # not spend the crossing jump over an opening or a blind edge.
                deck = max(
                    (
                        p
                        for p in agent.g.nodes
                        if p.kind in (1, 2)
                        and p.inside(s["footX"], -0.18)
                        and p.inside(target, -0.24)
                        and -0.1 <= s["footY"] - p.y <= 3.1
                    ),
                    key=lambda p: p.y,
                    default=None,
                )
            if (
                not deck
                or deck.kind == 4
                or not deck.inside(target, -0.18)
                or agent.g.price(target, deck.y, t) > 3.5
            ):
                return
            if style == "jump" and any(
                m["role"] == "points"
                and m["left"] < target < m["right"]
                and 0.84 < (m["top"] + m["bottom"]) * 0.5 - s["footY"] < 3.75
                and t - at < 38
                for at, m in (agent.surface_monitor.known.values() if agent.surface_monitor else ())
            ):
                return
        value, gap, _projected = exposure(s, shots, style, dir, age, shield)
        options.append((round(value + fee, 4), -gap, style, dir))

    for way in (0, -1, 1):
        if way and s["rays"][side(way)] < 0.9:
            continue
        if not s["motionClip"] and not prior[3]:
            compare("walk", way, 0.17 + 0.05 * (k != way))
        if (
            (s["grounded"] or (not s["airJumpCount"] and s["vy"] < 1))
            and s["rays"][4] > 3.18
            and eta >= 4
        ):
            compare("jump", way, 0.25 + 0.03 * (way != k))
    if s["dashReady"] and eta <= 9 and (mode != "continue" or age >= 11):
        compare("dash", heading, 0.11)
    if not options:
        return prior
    price, _room, style, way = min(options)
    d["linecast"] = dict(shot=sorted(hits), prior=key, before=round(cost, 3), after=price, eta=eta)
    if price + 0.12 >= cost:
        return prior
    return {"jump": 3, "dash": 6, "walk": 0}[style] + axis(way), "linecast_" + style, eta, True
