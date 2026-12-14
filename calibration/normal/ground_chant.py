"""Track a thin, persistent spell at its ground anchor, including after a blink.

Evidence comes from visible windup phase slopes and previous foot positions.
No event stream, boss clock, fixed arena coordinates or stored world states.
"""

from terrain import entities, sign, axis, side


class Chant:
    def __init__(self):
        self.pending = {}
        self.fields = {}
        self.jumped = -99
        self.last_air = -99
        self.flight = None

    def observe(self, b, s, t):
        present = set()
        for q in entities(s):
            if q["clip"] != "Casting" or q["age"] is None:
                continue
            uid = q["uid"]
            present.add(uid)
            p = self.pending.get(uid)
            if not p or q["age"] < p["phase"] - 0.01:
                if 0 <= q["age"] < 0.044:
                    self.pending[uid] = dict(
                        at=t,
                        phase=q["age"],
                        foot=b["footX"],
                        floor=q["y"],
                        steps=0,
                        good=0,
                        confirmed=False,
                    )
                continue
            gap = q["age"] - p["phase"]
            p["phase"] = q["age"]
            p["steps"] += 1
            if 0.0145 <= gap <= 0.0195:
                p["good"] += 1
            if p["steps"] >= 4 and p["good"] >= 0.9 * p["steps"] and not p["confirmed"]:
                p["confirmed"] = True
                self.fields[(uid, p["at"])] = dict(
                    uid=uid, x=p["foot"], y=p["floor"], on=p["at"] + 48, off=p["at"] + 348
                )
        for key in list(self.pending):
            if key not in present:
                p = self.pending.pop(key)
                if t - p["at"] < 46:
                    self.fields.pop((key, p["at"]), None)
        self.fields = {k: q for k, q in self.fields.items() if t < q["off"]}
        if s["grounded"] and t - self.jumped > 5:
            self.flight = None

    def propose(self, s, t, d, vote):
        if not self.fields or d.get("task") != "fight" or s["blocked"]:
            return
        code, why, eta, urgent = vote
        if code >= 96 or urgent or d.get("intercept") or s["motionClip"] in ("Skill", "Dash"):
            return
        x = s["footX"]
        y = s["footY"]
        visible = [
            f
            for f in self.fields.values()
            if f["on"] - t <= 23 and abs(f["x"] - x) < 4.9 and -0.7 <= y - f["y"] <= 4.8
        ]
        if not visible:
            return
        f = min(visible, key=lambda p: abs(p["x"] - x))
        focus = next((p for p in entities(s) if p["uid"] == d.get("slot") and p["hp"] >= 1), None)
        if not focus:
            return
        offset = x - f["x"]
        reach = focus["x"] - f["x"]
        height = y - f["y"]
        lead = f["on"] - t
        if lead > 13 and abs(offset) > 2.76:
            return
        k = sign(reach) if abs(reach) > 0.42 else sign(offset)
        blocked = s["rays"][side(k)] < max(0.78, 2.73 - offset * k)
        if blocked:
            k = -k
        target = focus["dx"]
        pressed = 0 if not (code % 3 and code <= 8) else sign(code % 3 - 1.5)

        def select(button, mode):
            d["chant"] = dict(
                uid=f["uid"],
                dx=round(offset, 2),
                height=round(height, 2),
                onset=lead,
                remaining=f["off"] - t,
                prior=code,
                why=why,
            )
            return (button, mode, max(0, lead), True)

        inside = abs(offset) < 2.40
        if not s["grounded"]:
            if not inside and not self.flight:
                return
            if (
                not s["motionClip"]
                and not focus["immune"]
                and abs(target) < 1.43
                and target * s["facing"] > -0.28
                and -1.85 < focus["dy"] < 0.84
                and height > 0.52
                and t - self.last_air > 14
                and s["vy"] < -2.2
            ):
                self.last_air = t
                return select(9 + axis(target, 0.52), "field_air_strike")
            if self.flight and t - self.jumped < 48 and height > 0.37:
                # Preserve lateral movement once airborne, while the actor
                # may continue to attack from a safe edge.
                if offset * k < 2.55 and s["rays"][side(k)] > 0.63:
                    return select(axis(k), "leave_cast_area")
                if abs(target) > 2 and target * k > 0:
                    return
                return select(0, "land_beyond_field")
            if (
                inside
                and height < 1.22
                and s["vy"] < -3
                and not s["airJumpCount"]
                and s["rays"][4] > 2.7
                and t - self.jumped > 15
            ):
                self.flight = k
                self.jumped = t
                return select(3 + axis(k), "extend_above_field")
            return
        if inside:
            if (
                lead > 13
                and s["motionClip"] == ""
                and 2.64 - abs(offset) < 0.068 * lead
                and offset * k > 0
            ):
                return select(axis(k), "clear_spell_footprint")
            if lead <= 12 and t - self.jumped >= 12 and s["rays"][4] > 2.85:
                self.flight = k
                self.jumped = t
                return select(3 + axis(k), "jump_floor_spell")
            if 12 <= code <= 14:
                return select(axis(k), "release_before_field")
            return
        if abs(offset) > 3.65 or f["off"] - t < 6:
            return
        if abs(focus["dy"]) < 1.12 and abs(target) < 1.42 and not focus["immune"]:
            return
        # Continue to shoot from outside. Don't run back in immediately.
        if (
            lead <= 8
            and abs(offset) < 2.94
            and pressed * offset < 0
            and s["rays"][4] > 2.92
            and t - self.jumped >= 12
        ):
            if 6 <= code <= 8:
                return
            if abs(reach) < 2.16 and t - self.jumped < 66:
                return select(0, "keep_safe_margin")
            self.flight = sign(target)
            self.jumped = t
            return select(3 + axis(target), "cross_active_field")
