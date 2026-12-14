"""Transient action choice to leave a visible, persistent hit volume.
Use only the exposed current velocities and previously measured contacts
of this projectile. Reject proposed landings without evidence of support.
"""

from terrain import axis, side, sign
from orbital import detect
from disc_path import SHIFTS, forecast_y


def assess(s, t, d, a, vote):
    code, why, eta, urgent = vote
    if (
        d.get("task") not in ("fight", "explore")
        or code >= 96
        or s["blocked"]
        or d.get("committed_drop")
        or "spring_transfer" in d
        or d.get("crossing")
        or d.get("floor_alert")
        or d.get("field")
        or s["motionClip"] == "Skill"
        or (6 <= code <= 8 and s["dashReady"])
    ):
        return
    arcs = [p for p in detect(s, a.seen) if p[6] >= 16 and abs(p[1]) <= 5.2 and abs(p[2]) < 4.5]
    if not arcs:
        return
    # At the edge of a platform the ordinary controller may have ruled
    # out a dash. Still try a supported jump if the same visible volume
    # is about to re-enter after a confirmed contact.
    repeat = any(0 <= t - a.orbital.last.get(p[0], -99) < p[6] for p in arcs)
    pinned = repeat and s["grounded"] and why in ("edge_brake", "none", "reserve_cast")

    rolling = s["motionClip"] == "Dash"
    if (
        urgent
        and why
        not in (
            "keep_landing",
            "land_below_roof",
            "glide_clear",
            "complete_evasion",
            "keep_ball_cover",
            "edge_brake",
        )
    ) or (not rolling and s["grounded"] and not pinned):
        return
    age = min(24, max(0, t - a.stride.used))
    if rolling and a.stride.protected and age < 10:
        return
    heading = a.stride.heading or s["facing"]
    move = sign(code % 3 - 1.5) if 0 < code < 9 and code % 3 else 0
    if rolling:
        move = heading
    pace = min(0.121, max(0.083, abs(s["vx"]) / 60))
    x, y = s["footX"], s["footY"]

    def risk(kind, k):
        hold = 24 if kind == "dash" else 24 - age if kind == "glide" else 0
        protected = (
            12
            if kind == "dash"
            else max(0, 12 - age)
            if kind == "glide" and a.stride.protected
            else 0
        )
        distance = max(0.0, s["rays"][side(k)] - 0.335)
        last = {}
        cost = 0.0
        first = 99
        for j in range(1, 28):
            if j <= protected:
                continue
            if kind == "dash":
                forward = SHIFTS[min(24, j)]
            elif kind == "glide":
                forward = SHIFTS[min(24, j + age)] - SHIFTS[age] + max(0, j - hold) * pace
            else:
                forward = min(16, j) * pace
            dx = min(distance, forward) * k
            dy = forecast_y(s, j, kind == "rise", hold)
            for uid, px, py, u, v, r, period in arcs:
                if t + j - last.get(uid, a.orbital.last.get(uid, -99)) < period:
                    continue
                # Capsule around the visible player. Lateral threshold
                # is narrower than vertical reach in matched contacts.
                if ((px + u * j - dx) / (r * 0.80)) ** 2 + ((py + v * j - dy) / r) ** 2 <= 1:
                    first = min(first, j)
                    cost += 1.12 - 0.023 * j
                    last[uid] = t + j
        return cost, first, last

    mode = "glide" if rolling else "rise" if 3 <= code <= 5 else "move"
    price, first, unsafe = risk(mode, move)
    if first > 13:
        return
    choices = []

    def compare(kind, k):
        length = 2.68 if kind == "dash" else 1.52
        span = min(length, s["rays"][side(k)] - 0.32)
        if k and span < 0.71:
            return
        end = x + k * span
        decks = [
            p
            for p in a.g.nodes
            if p.kind in (1, 2)
            and p.inside(end, -0.20)
            and p.inside(x, 0.18)
            and -0.23 < y - p.y < 3.72
            and not any(q.kind == 4 and q.dx(end) < 0.3 and abs(q.y - p.y) < 0.9 for q in a.g.nodes)
        ]
        if not decks:
            return
        floor = max(decks, key=lambda p: p.y)
        score, gap, other = risk(kind, k)
        fee = (0.12 if kind == "dash" else 0.18 if kind == "rise" else 0.055) + 0.08 * (k != move)
        fee += min(0.26, 0.03 * a.g.price(end, floor.y, t))
        if gap > 5 and score + fee + 0.08 < price:
            choices.append((score + fee, -gap, kind, k))

    if s["dashReady"] and first <= 9 and (not rolling or age >= 12):
        compare("dash", heading)
    if pinned and not rolling and mode != "rise" and first > 3 and s["rays"][4] > 3.18:
        for k in (0, -1, 1):
            compare("rise", k)
    elif not rolling and not s["motionClip"] and first > 2:
        for k in (move, 0, -1, 1):
            if k != move and mode != "rise":
                compare("move", k)
            if mode != "rise" and s["airJumpCount"] == 0 and s["vy"] <= 0.3 and s["rays"][4] > 3.06:
                compare("rise", k)
    if not choices:
        return
    value, _, action, k = min(choices)
    d["volume_escape"] = dict(
        estimated=round(price, 2),
        after=round(value, 2),
        prior=code,
        why=why,
        eta=first,
        hazards=sorted(unsafe),
    )
    return {"dash": 6, "rise": 3, "move": 0}[action] + axis(k), "orbit_" + action, first, True
