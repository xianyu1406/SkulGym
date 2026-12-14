"""Rescue mobility when cooldown overlaps a close melee window.
The return target moves with both the mobile threat and the supporting surface.
"""

from terrain import axis, sign, side, entities


class Foothold:
    def __init__(self):
        self.last = -150
        self.origin = None
        self.edge = None

    def choose(self, s, t, d, a, vote):
        code, why, eta, urgent = vote
        if d.get("task") != "fight" or s["blocked"]:
            self.origin = None
            return vote
        if s["grounded"]:
            if t - self.last > 5:
                self.origin = None
        if s["motionClip"] in ("Dash", "Skill"):
            return vote
        if not s["grounded"]:
            if (
                not self.origin
                or t - self.last > 54
                or urgent
                or 0 < eta <= 10
                or why in ("limit_ascent", "air_cover")
            ):
                return vote
            source, x, base = self.origin
            enemies = entities(s)
            main = next((v for v in enemies if v["uid"] == source), None)
            h = s["footY"] - base
            if h > 3.6 or h < -0.4 or s["vy"] > 16:
                self.origin = None
                return vote
            if main is not None and abs(main["dy"] + h) < 1.2:
                target = self.edge.secure(main["x"] + sign(x - main["x"]) * 0.44, 0.88)
                if (
                    abs(main["dx"]) < 1.12
                    and h < 1.0
                    and s["vy"] < -1
                    and t - self.last > 19
                    and not s["motionClip"]
                ):
                    return 9 + axis(main["dx"], 0.26), "descending_reply", eta, False
            else:
                target = x
            return axis(target - s["footX"], 0.13), "recover_footing", eta, False
        if why in ("rise_over_charge", "rise_over_line"):
            if a.g.current:
                self.last = t
                self.edge = a.g.current
                self.origin = d["slot"], a.g.current.secure(s["footX"], 1.0), s["footY"]
                a.motion.leg = None
                a.motion.flight.call = None
            return vote
        # Do not break an imminent dash or delay a charge for an optional jump.
        if s["dashReady"] or code in (3, 4, 5, 6, 7, 8, 96, 98) or t - self.last < 38:
            return vote
        if why not in ("reserve_cast", "none", "avoid_lock", "save_dash", "reserve_second"):
            return vote
        deck = a.g.current
        if not deck or deck.kind == 4 or deck.span() < 1.98 or s["rays"][4] < 3.87:
            return vote
        notices = []
        cd = round(s["dashCd"] * 42)
        for q in entities(s):
            kind = q["kind"]
            clip = q["clip"]
            if abs(q["dy"]) > 0.93 or abs(q["dx"]) > 2.65 or not clip or q["age"] is None:
                continue
            key = (kind, clip)
            info = PARAMS.get(key)
            if not info:
                data = (
                    a.phasebuffer.spec.get(kind + "/" + clip, ())
                    if a.phasebuffer and q["age"] is not None
                    else ()
                )
                if not data:
                    continue
                p = data[0]
                info = (
                    p["rate"],
                    p["first"],
                    p["radius"],
                    p["radius"] if p["positional"] else 0.81,
                )
            length, impact, radius, back = info
            left = impact - round(q["age"] * length)
            if left < 6 or left > 14 or cd < left - 1:
                continue
            if not -back <= -q["face"] * q["dx"] <= radius:
                continue
            notices.append((left, q))
        if notices:
            timing, q = min(notices, key=lambda z: z[0])
            self.last = t
            self.edge = deck
            aim = deck.secure(q["x"] + sign(q["dx"]) * 0.57, 0.84)
            self.origin = q["uid"], aim, s["footY"]
            a.motion.leg = None
            a.motion.flight.call = None
            d["landing_reserve"] = dict(
                cd=cd, eta=timing, uid=q["uid"], offset=round(aim - s["footX"], 3)
            )
            return 3 + axis(aim - s["footX"], 0.4), "escape_on_cooldown", timing, True
        return vote


# (animation ticks, measured active tick, frontal reach, reach behind).
# X/Y remain in measured local game units, not future trajectories.
PARAMS = {
    ("Ent", "Attack"): (105, 45, 1.64, 0.72),
    ("CarleonRecruit", "Attack"): (87, 45, 1.78, 0.76),
    ("CarleonManAtArms", "Attack"): (150, 60, 2.36, 0.78),
    ("ForestKeeper", "Attack_Melee"): (120, 66, 2.0, 2.14),
    ("BlossomEnt", "Attack"): (96, 36, 2.35, 1.55),
}
