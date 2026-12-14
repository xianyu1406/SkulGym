"""Keep a currently active evasion on a known, supported landing.
The arbitration never initiates an extra dash or overrides an edge brake.
"""

from terrain import axis, entities, side


def preserve(s, t, d, agent, vote, forecast=False):
    code, reason, lead, urgent = vote
    if (
        not 9 <= code <= 17
        or reason not in ("none", "melee", "advance")
        or urgent
        or d["task"] != "fight"
        or s["motionClip"] != "Dash"
        or not agent.stride.protected
        or s["blocked"]
    ):
        return vote
    age = t - agent.stride.used
    if not 0 < age <= 13:
        return vote
    x, y = s["footX"], s["footY"]
    g = agent.g
    p = g.current
    if not p or not s["grounded"] or p.kind == 4:
        return vote
    # Bound continuing displacement to avoid overrun even if the held
    # direction differs from the actual dash heading.
    extra = 2.65 if age < 5 else 1.47 if age < 9 else 0.86
    for k in (-1, 1):
        stop = x + min(extra, max(0.0, s["rays"][side(k)] - 0.34)) * k
        if not p.inside(stop, -0.19) or g.price(stop, y, t) > 1.39:
            return vote
    signals = d.get("proactive", []) + d.get("approaching", [])
    impacts = sum(-1 <= q["eta"] <= min(7, 15 - age) for q in signals)
    active = sum(
        1
        for q in entities(s)
        if q["hp"] >= 1
        and abs(q["dx"]) < 3.75
        and abs(q["dy"]) < 2.8
        and ("Attack" in q["clip"] or "Tackle" in q["clip"])
    )
    if not impacts and active < 2 and not forecast:
        return vote
    d["guard_tail"] = dict(
        age=age, warnings=impacts, overlap=active, forecast=bool(forecast), before=code
    )
    return 0, "defer_cancel", lead, True
