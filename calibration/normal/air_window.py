"""Align descending attacks with measured effect time, not with touchdown.
Only select a secondary if it is already in the projected arc and the main
target cannot be hit. Do not send the horizontal component away from the
route; defensive inputs always arbitrate afterwards.
"""

from terrain import entities, axis, sign, side


def before_landing(s, d):
    if (
        s["grounded"]
        or s["blocked"]
        or s["motionClip"]
        or s["vy"] > -3.8
        or d.get("task") != "fight"
        or d["base"] not in (0, 1, 2, 9, 10, 11)
        or d.get("committed_drop")
        or d.get("spring_transfer")
        or d.get("crossing")
    ):
        return
    vx = s["vx"] / 60.0
    vy = s["vy"] / 60.0
    space = max(0, s["rays"][12] - 0.44)
    if space < 0.63:
        return
    offset = 4 * vy - 4 * 5 / 180.0
    if -offset + 0.05 > space:
        return
    facing = s["facing"]
    poses = []
    for q in entities(s):
        if q["hp"] < 1 or q["immune"] or abs(q["vy"]) > 3.21:
            continue
        dy = q["dy"] + q["vy"] * 4 / 60 - offset
        dx = q["dx"] + max(-0.75, min(0.75, q["vx"] * 4 / 60)) - 0.5 * vx * 4
        if not -0.19 <= dx * facing <= 1.49 or not -1.36 <= dy <= 0.21:
            continue
        if s["rays"][side(sign(dx))] < abs(dx) - 0.11:
            continue
        # Demand actual forward visibility and preserve the main pursuit.
        carried = q["uid"] == d.get("slot")
        if not carried and (abs(q["dx"]) > 1.21 or abs(q["dy"]) > 2.42):
            continue
        if carried and q["dy"] > -0.66:
            continue
        poses.append((int(carried), -abs(dx), q["uid"], dx, dy))
    if not poses:
        return
    main, _, uid, dx, dy = max(poses)
    d["swing_window"] = dict(
        victim=uid,
        main=bool(main),
        dx=round(dx, 3),
        dy=round(dy, 3),
        prior=d["base"],
        route=d["nav"],
    )
    return 9 + axis(dx, 0.42), "before_landing" if main else "strike_in_passing"
