"""Preserve a second jump for the predicted descent through several windups."""

from terrain import entities, axis


def exposure(s, t, d, a, vote, spec):
    code, why, eta, impact = vote
    if (
        not spec
        or d["task"] != "fight"
        or s["grounded"]
        or s["blocked"]
        or s["motionClip"]
        or s["airJumpCount"]
        or s["rays"][4] < 3.48
        or s["vy"] > 1.65
        or s["vy"] < -10.8
        or s.get("evasion",getattr(getattr(a,"stride",None),"protected",False))
        or impact
        and code != 0
        or 3 <= code <= 8
        or why in ("limit_ascent", "air_cover")
    ):
        return vote
    x, y = s["footX"], s["footY"]
    observed = []
    # Contact is predicted against a ballistic descent, not current height.
    for q in entities(s):
        if (
            q["hp"] < 1
            or not q["clip"]
            or not q["age"]
            or abs(q["dx"]) > 3.2
            or not -3.25 < q["dy"] < -0.75
        ):
            continue
        for h in spec.get(q["kind"] + "/" + q["clip"], ()):
            ticks = h["first"] - round(q["age"] * h["rate"])
            if not -2 <= ticks <= 14 or abs(q["dx"]) > max(2.0, h["radius"] + 0.55):
                continue
            lead = max(0, ticks) + 3
            gap = -q["dy"] + lead * s["vy"] / 60 - lead * (lead + 1) / 180
            if gap > max(1.94, h["height"] + 0.68):
                continue
            observed.append((q["uid"], ticks, round(gap, 3), q["y"], h["cost"]))
    if len(set(p[0] for p in observed)) < 2 or not observed:
        return vote
    floor = max(q[3] for q in observed)
    under = [
        p for p in a.g.nodes if p.kind in (1, 2) and abs(p.y - floor) < 0.51 and p.inside(x, -0.35)
    ]
    if not under or min(a.g.price(x, p.y, t) for p in under) > 1.3:
        return vote
    if any(a.g.price(x, y + h, t) > 2 for h in (1.35, 2.28)):
        return vote
    d["crossfire"] = observed
    return 3, "rise_over_overlap", max(0, min(q[1] for q in observed)), True
