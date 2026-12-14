"""Use the public animation phase to avoid cancelling the first contact of
a normal attack with a skill. All defensive arbitration remains downstream."""

from terrain import entities, axis


def weave(s, d, ready):
    if not ready or d.get("task") != "fight" or not s["grounded"] or s["blocked"]:
        return
    current = s["motionClip"]
    if current not in ("", "AttackA", "AttackB"):
        return
    goal = next(
        (q for q in entities(s) if q["uid"] == d.get("slot") and q["hp"] > 0 and not q["immune"]),
        None,
    )
    if not goal or goal["maxhp"] < 180 or abs(goal["dy"]) > 0.65 or abs(goal["vy"]) > 4.0:
        return
    reach = goal["dx"] * s["facing"]
    if not -0.10 <= reach <= 1.49:
        return
    action = d["base"]
    phase = s["motionTime"]
    if current and (phase is None or phase < 0.0 or phase > 1.15):
        return
    if current and phase < (0.365 if current == "AttackA" else 0.222):
        if 12 <= action <= 14:
            return 0, "wait_for_basic_contact"
        return
    if not 9 <= action <= 11 or goal["hp"] < 32 or reach > 0.55:
        return
    # The projectile can connect at very short range. Do not turn the
    # character to chase an actor which has passed behind the sprite.
    return 12 + axis(goal["dx"], 0.23), "weave_at_contact"
