"""Persist a hazard after an observed enemy death.
Estimates are keyed by a public enemy class, never by encounter or location.
Several effects can overlap: require a verified landing before moving.
"""

from terrain import entities, sign, side, axis
from disc_path import forecast_y

# time to active, half width plus player body and drift, vertical clearance.
POSTMORTEM = {"DarkOgre": (67, 2.52, 2.48)}


class Aftershock:
    def __init__(self):
        self.zones = {}
        self.until = -1
        self.jump = None

    def observe(self, b, s, t):
        self.zones = {k: p for k, p in self.zones.items() if t <= p["due"] + 2}
        if self.jump and (t - self.jump[0] > 30 or t - self.jump[0] > 7 and s["grounded"]):
            self.jump = None
        if not s["events"]:
            return
        gone = {q["src"] for q in s["events"] if q["kind"] == "death" and q["dead"]}
        if not gone:
            return
        for q in entities(b):
            uid = q["uid"]
            profile = POSTMORTEM.get(q["kind"])
            if uid not in gone or not profile or uid in self.zones:
                continue
            wait, r, h = profile
            self.zones[uid] = dict(
                uid=uid, born=t, due=t + wait, x=q["x"], y=q["y"], reach=r, top=h
            )

    def avoid(self, s, t, d, a, prior):
        code, why, eta, urgent = prior
        if (
            s["blocked"]
            or s["motionClip"] == "Skill"
            or code >= 96
            or d.get("committed_drop")
            or d.get("spring_transfer")
        ):
            return
        if s["motionClip"] == "Dash" and a.stride.protected and t < self.until:
            return 0, "protect_aftershock", 0, True
        if not self.zones or urgent and 6 <= code <= 8:
            return
        if self.jump and not s["grounded"] and not s["airJumpCount"] and s["motionClip"] != "Dash":
            started, k, when = self.jump
            if t - started >= 10 and 1 <= when - t <= 15 and s["rays"][4] > 1.83:
                self.jump = None
                return 3 + axis(k), "raise_beyond_blast", when - t, True
        x = s["footX"]
        y = s["footY"]
        active = []
        for box in self.zones.values():
            lead = box["due"] - t
            if not 1 <= lead <= 26:
                continue
            diff = x - box["x"]
            height = y - box["y"]
            vertical = height + forecast_y(s, lead, False, 0)
            if (
                abs(diff) > box["reach"] + 2.8
                or max(height, vertical) < -1.01
                or min(height, vertical) > box["top"]
            ):
                continue
            direction = sign(code % 3 - 1.5) if code < 9 and code % 3 else 0
            predicted = diff + (
                direction * 0.093 * lead if not s["motionClip"] else min(lead, 9) * s["vx"] / 60.0
            )
            if abs(diff) > box["reach"] and (
                abs(predicted) > box["reach"] and diff * predicted > 0
            ):
                continue
            active.append((lead, box, diff, height, vertical))
        if not active:
            return
        lead, box, diff, height, pred = min(active, key=lambda z: (z[0], abs(z[2])))
        d["aftershock"] = dict(
            lead=lead,
            uid=box["uid"],
            dx=round(diff, 2),
            dy=round(height, 2),
            prior=code,
            overlap=len(active),
        )
        if urgent and 0 < eta < lead and why not in ("keep_landing", "reserve_cast", "edge_brake"):
            return
        if s["motionClip"] == "Dash" and a.stride.protected and t - a.stride.used + lead <= 12:
            return 0, "finish_aftershock_cover", lead, True
        options = []
        k = sign(diff)
        heading = a.stride.heading or s["facing"]

        def supported(direction, length):
            span = min(length, s["rays"][side(direction)] - 0.31)
            dest = x + direction * span
            if span < 0.7:
                return False
            return any(
                v.kind in (1, 2)
                and -0.27 < y - v.y < 3.06
                and v.inside(dest, -0.23)
                and v.inside(x, 0.10)
                and a.g.price(dest, v.y, t) < 4.7
                for v in a.g.nodes
            )

        if abs(diff) > box["reach"] + 0.07 and not urgent and code <= 5:
            return 0, "wait_beyond_blast", lead, False
        if (
            lead <= 8
            and s["dashReady"]
            and supported(heading, 2.66)
            and (s["motionClip"] != "Dash" or t - a.stride.used >= 12)
        ):
            self.until = t + 13
            return 6 + axis(heading), "aftershock_dash", lead, True
        if (
            lead <= 14
            and s["grounded"]
            and s["dashReady"]
            and not supported(heading, 2.66)
            and supported(-heading, 2.66)
            and lead >= 8
        ):
            return axis(-heading), "face_open_floor", lead, False
        if (
            8 <= lead <= 24
            and not s["motionClip"]
            and not urgent
            and supported(k, 1.41)
            and abs(diff) + 0.08 * lead > box["reach"] + 0.14
        ):
            if not any(
                abs(x + k * 0.08 * lead - f["x"]) < f["reach"] and abs(f["due"] - box["due"]) < 10
                for _, f, *_ in active
                if f != box
            ):
                return axis(k), "clear_aftershock", lead, False
        if (
            12 <= lead <= 24
            and s["grounded"]
            and s["rays"][4] > 3.66
            and not (s["dashReady"] and supported(heading, 2.66))
            and not self.jump
        ):
            direction = k if supported(k, 1.94) else 0
            self.jump = (t, direction, box["due"])
            return 3 + axis(direction), "jump_aftershock", lead, True
        if lead <= 19 and code in (6, 7, 8, 12, 13, 14) and not urgent:
            return code % 3, "save_for_aftershock", lead, False
