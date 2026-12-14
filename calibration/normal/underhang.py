"""Low-clearance crossings. Predict position against the underside *ahead*
of the player instead of relying on the single current vertical ray."""

import math
from terrain import sign, side, axis, entities
from overhead import projected


def plan(s, t, e, g):
    x, y = s["footX"], s["footY"]
    p = e.dst
    if (
        e.mode not in ("span", "bridge")
        or p.kind not in (1, 2)
        or not s["grounded"]
        or s["motionClip"]
        or not -0.15 <= y - p.y < 4.2
        or not 2.8 <= p.dx(x) < 6.38
        or p.span() < 1.3
        or e.risk > 1.85
    ):
        return
    k = sign(e.target - x)
    low = p.dx(x)
    aim = abs(e.target - x)
    if s["rays"][side(k)] < min(2.54, low - 0.7) or s["facing"] != k:
        return
    clear = min([g.headroom(x + k * low * point / 10, y) for point in range(11)])
    if clear < 2.3 or clear > 4.36:
        return
    rise = clear - 1.49
    # Compare possible heights on the measured gravity curve. A boost
    # cancels vertical speed. The travel forecast is recomputed in flight.
    options = []
    for delay in (4, 8, 12, 16):
        height = projected(math.sqrt(200.0), delay)
        if height > rise:
            continue
        residual = math.sqrt(max(0, 180 * (height + y - p.y) + 0.25)) - 0.5
        flight = max(0, residual)
        reach = delay / 12 + 2.495 + flight / 12
        if reach < low + 0.13:
            continue
        quality = min(0.85, reach - low, p.span() - 0.22) - 0.16 * abs(height - 1.26) - 0.01 * delay
        options.append((quality, height, delay, reach))
    if not options:
        return
    _, ceiling, at, landing = max(options)
    return dict(
        dir=k,
        ceiling=round(clear, 3),
        excess=round(ceiling, 3),
        launch=at,
        origin=y,
        reach=round(landing, 3),
        width=p.span(),
        forward=aim,
        at=t,
        x=e.target,
        y=p.y,
    )


def wait_for_charge(s, t, ceiling):
    if not ceiling or s["dashReady"]:
        return False
    ticks = s["dashCd"] * 42.0
    if not 0.5 < ticks <= 36:
        return False
    if any(q["hp"] >= 1 and abs(q["dx"]) < 3.75 and abs(q["dy"]) < 1.55 for q in entities(s)):
        return False
    return ticks > ceiling["launch"] - 2


def feedback(s, t, c):
    dx = c["x"] - s["footX"]
    k = c["dir"]
    offset = k * dx
    age = t - c["at"]
    height = s["footY"] - c["origin"]
    free = s["motionClip"] == ""
    if age > 122 or offset < -0.6 or s["footY"] < c["y"] - 0.63:
        return
    steer = axis(dx, 0.16)
    if (
        free
        and age < 23
        and s["dashReady"]
        and s["facing"] * k > 0
        and offset > 1.79
        and s["rays"][side(k)] > 1.55
        and (height >= c["excess"] - 0.08 or age >= c["launch"])
    ):
        return 6 + axis(k), "underhang_glide"
    if s["motionClip"] == "Dash":
        return 0, "underhang_hold"
    return steer, "underhang_steer"
