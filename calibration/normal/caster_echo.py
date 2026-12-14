"""Multi-stage airborne spells. Distinguish visually identical windups by
their past visible clock samples. Keep the floor position at each warning.
"""

from terrain import axis, sign, side, entities
from disc_path import forecast_y


class Echo:
    def __init__(self):
        self.active = {}
        self.positions = {}
        self.keep = -1
        self.last = -90

    def observe(self, s, t):
        self.positions[t] = (s["footX"], s["footY"])
        self.positions.pop(t - 97, None)
        present = {}
        for q in entities(s):
            if q["clip"] not in ("Attack4(re)", "Attack3(Ready)") or q["age"] is None:
                continue
            uid = q["uid"]
            y = self.active.get(uid)
            if y and y["name"] == q["clip"] and y["age"] <= q["age"] and y["t"] + 1 == t:
                v = q["age"] - y["age"]
                y.update(age=q["age"], t=t)
                if v > 0.0001:
                    y["rate"] = v if y["rate"] is None else 0.8 * y["rate"] + 0.2 * v
            else:
                y = dict(t=t, begin=t, rate=None, age=q["age"], name=q["clip"])
            present[uid] = y
        self.active = present

    def warnings(self, s, t):
        out = []
        x = s["footX"]
        for a in entities(s):
            p = self.active.get(a["uid"])
            if not p or p["t"] != t or not p["rate"]:
                continue
            rate = p["rate"]
            if p["name"] == "Attack4(re)" and 0.0077 < rate < 0.009:
                # Several bursts are aimed near a position occupied earlier.
                # Check the old position, not current caster distance.
                age = round(p["age"] * 120) - 1
                for due in (35, 77, 120):
                    gap = due - age
                    if not -1 <= gap <= 23:
                        continue
                    old = self.positions.get(t + gap - 35)
                    if old is None:
                        continue
                    dx = x - old[0]
                    projected = dx + s["vx"] * min(max(gap, 0), 8) / 60
                    if abs(dx) > 2.55 and abs(projected) > 2.30 and dx * projected > 0:
                        continue
                    if (
                        min(
                            s["footY"] - old[1],
                            s["footY"] - old[1] + forecast_y(s, max(1, gap), False, 0),
                        )
                        > 3.2
                    ):
                        continue
                    out.append(
                        dict(
                            uid=a["uid"],
                            kind="series",
                            due=max(0, gap),
                            offset=round(dx, 3),
                            toward=a["dx"],
                        )
                    )
            elif p["name"] == "Attack3(Ready)":
                if 0.05 < rate < 0.064:
                    gap = 23 - round(p["age"] * 18)
                elif 0.10 < rate < 0.12:
                    gap = 5 - round(p["age"] * 9)
                else:
                    continue
                if 0 <= gap <= 18 and abs(a["dx"]) <= 1.5 and not s["grounded"]:
                    out.append(
                        dict(
                            uid=a["uid"],
                            kind="lift",
                            due=gap,
                            offset=round(-a["dx"], 3),
                            toward=a["dx"],
                        )
                    )
        return sorted(out, key=lambda x: x["due"])

    def choose(self, s, t, d, agent, base):
        if s["blocked"] or d["task"] != "fight" or s["motionClip"] == "Skill":
            return
        code, why, due, urgent = base
        if s["motionClip"] == "Dash" and agent.stride.protected and t < self.keep:
            return 0, "maintain_echo", 0, True
        if urgent and 6 <= code <= 8:
            return
        options = self.warnings(s, t)
        if not options:
            return
        q = options[0]
        lead = q["due"]
        if (
            urgent
            and (not due or due <= lead)
            and why not in ("protect_cast_pulse", "keep_ball_cover")
        ):
            return
        d["delayed_echo"] = q | dict(prior=code)
        direction = agent.stride.heading or s["facing"]
        x = s["footX"]
        k = sign(q["offset"]) if abs(q["offset"]) > 0.2 else sign(q["toward"])

        def solid(k, amount):
            end = x + k * min(amount, max(s["rays"][side(k)] - 0.33, 0))
            return any(
                p.kind == 1
                and p.inside(x, 0.37)
                and p.inside(end, -0.14)
                and -0.3 <= s["footY"] - p.y <= 4.88
                for p in agent.g.nodes
            )

        if not solid(k, 1.35):
            k = -k
        rolling = s["motionClip"] == "Dash"
        age = t - agent.stride.used
        if rolling and agent.stride.protected and age + lead <= 12:
            return 0, "keep_over_echo", lead, True
        if (
            lead <= 7
            and s["dashReady"]
            and (not rolling or age >= 12)
            and solid(direction, 2.68)
            and t - self.last >= 12
        ):
            self.last = t
            self.keep = t + 13
            return 6 + axis(direction), "pulse_cross", lead, True
        if not s["dashReady"] and not rolling and 4 <= lead <= 21 and solid(k, 1.5):
            if s["grounded"] and s["motionClip"] and s["rays"][4] > 3.24 and lead > 10:
                return 3 + axis(k), "free_from_zone", lead, True
            if s["rays"][side(k)] > 1.25:
                return axis(k), "walk_out_of_echo", lead, True
        if not urgent and 8 <= lead <= 22 and (12 <= code <= 14 or 6 <= code <= 8):
            return code % 3, "keep_echo_charge", lead, False
        if (
            not urgent
            and q["kind"] == "lift"
            and lead >= 7
            and abs(q["offset"]) < 1.1
            and solid(k, 1.4)
        ):
            return axis(k), "leave_vertical_echo", lead, False
