"""Short-horizon controller for visible rising packets.
Arbitrate once after navigation. A dash can be spent a second time near
the *end of protection*, even while locomotion still says Dash. Prevent
committing to an escape direction for the entire rise when a second column
already spans it. No hazard generator, age field or room label is needed.
"""

from terrain import axis, side, sign
from disc_path import SHIFTS, forecast_y


def project(s, packets, age, heading, protect, kind, way):
    held = kind == "coast"
    dash = kind == "burst"
    lock = 24 if dash else max(0, 24 - age) if held else 0
    cover = 12 if dash else max(0, 12 - age) if held and protect else 0
    rise = kind == "rise"
    space = max(0.0, s["rays"][side(way)] - 0.32)
    pace = min(0.128, max(0.08333, abs(s["vx"]) / 60))
    hits = {}
    for h in range(19):
        if h < cover:
            continue
        if held:
            dx = SHIFTS[min(24, h + age)] - SHIFTS[age] + max(0, h - lock) * pace
        elif dash:
            dx = SHIFTS[h]
        else:
            dx = h * pace
        dx = way * min(dx, space)
        dy = forecast_y(s, h, rise, lock)
        for uid, x, y, u, v in packets:
            if uid in hits:
                continue
            if abs(x + h * u - dx) < 0.588 and -0.912 < y + h * v - dy < 0.82:
                hits[uid] = h + 1
    loss = sum(1.12 - h * 0.038 for h in hits.values())
    return loss, min(hits.values(), default=99), hits


def assess(s, t, d, a, vote):
    code, why, eta, urgent = vote
    if (
        code >= 96
        or d.get("committed_drop")
        or "spring_transfer" in d
        or d.get("crossing")
        or d.get("floor_alert")
        or s["blocked"]
        or s["motionClip"] == "Skill"
    ):
        return
    packets = []
    x, y = s["footX"], s["footY"]
    for p in s["orbs"]:
        if (
            p["src"] == s["playerId"]
            or not p["name"].startswith("FlameFlowerProjectile")
            or abs(p["vx"]) > 0.04
            or p["vy"] < 0.09
            or abs(p["x"] - x) > 4.3
            or abs(p["y"] - y) > 5.0
        ):
            continue
        packets.append((p["id"], p["x"] - x, p["y"] - y - 0.45, p["vx"], p["vy"]))
    if not packets:
        return
    phase = s["motionClip"]
    rolling = phase == "Dash"
    age = min(24, max(0, t - a.stride.used))
    heading = a.stride.heading or s["facing"]
    protected = a.stride.protected
    if 6 <= code <= 8 and s["dashReady"]:
        return
    k = heading if rolling else sign(code % 3 - 1.5) if code < 9 and code % 3 else 0
    mode = "coast" if rolling else "rise" if 3 <= code <= 5 else "drift"

    def check(kind, way):
        return project(s, packets, age, heading, protected, kind, way)

    risk, lead, hits = check(mode, k)
    if not hits or lead > 9:
        return
    if rolling and protected and age < 10:
        return
    if urgent and why not in (
        "continue_wave_cross",
        "through_wave",
        "finish_wave_cross",
        "keep_device_dash",
        "glide_clear",
        "evade",
        "jump_across_wave",
        "keep_landing",
    ):
        return

    # A movement veto needs real supporting terrain. Do not spend the
    # crossing jump in a shaft or try an unexplored transfer under fire.
    def deck(way, span):
        stop = x + way * span
        for p in a.g.nodes:
            if (
                p.kind in (1, 2)
                and -0.25 < y - p.y < 3.55
                and p.inside(stop, -0.16)
                and p.inside(x, 0.02)
            ):
                if any(
                    q.kind == 4 and q.dx(stop) < 0.54 and abs(q.y - p.y) < 0.97 for q in a.g.nodes
                ):
                    continue
                return p
        return None

    options = []

    def note(action, u, fee):
        cost, gap, after = check(action, u)
        if gap <= 4 or cost + fee + 0.09 >= risk:
            return
        options.append((cost + fee, -gap, action, u, tuple(sorted(after))))

    if s["dashReady"] and (not rolling or age >= 12):
        run = min(2.68, s["rays"][side(heading)] - 0.33)
        if run > 0.67 and deck(heading, run):
            note("burst", heading, 0.055)
    if not rolling and not phase and lead >= 3:
        if (
            lead >= 4
            and not (3 <= code <= 5)
            and (s["grounded"] or not s["airJumpCount"] and s["vy"] < 0.5)
            and s["rays"][4] > 2.78
        ):
            if deck(k, 1.62):
                note("rise", k, 0.17)
        if not (3 <= code <= 5):
            for u in (0, 1, -1):
                if u == k or (u and s["rays"][side(u)] < 1.13):
                    continue
                if deck(u, 1.12):
                    note("drift", u, 0.24 + 0.12 * (u * k < 0))
    if not options:
        return
    price, _, kind, direction, future = min(options)
    d["jet"] = dict(
        age=age,
        previous=code,
        why=why,
        prior=round(risk, 3),
        cost=round(price, 3),
        hazards=sorted(hits),
        eta=lead,
        after=future,
        second=rolling,
    )
    return {"burst": 6, "drift": 0, "rise": 3}[kind] + axis(direction), "jets_" + kind, lead, True
