"""Visible animation -> space-time interception for heavy, delayed attacks.
Keep an anchor in world space when a remote attack has already committed.
Parameters are pure telemetry fits, not active hit volumes.
"""

from functools import lru_cache
from pathlib import Path
from terrain import entities, axis, sign, side, read
from disc_path import forecast_y


@lru_cache(maxsize=1)
def config():
    return read(Path(__file__).resolve().parents[2] / "configs/normal/impact02.json")


class Impacts:
    def __init__(self):
        self.anchor = {}
        self.last = -80
        self.rising = None
        self.hold = -30

    def observe(self, b, s, t):
        table = config()["actors"]
        seen = set()
        for q in entities(s):
            p = table.get(q["kind"], {}).get(q["clip"])
            if not p or q["age"] is None or p["type"] != "follow":
                continue
            uid = q["uid"]
            seen.add(uid)
            old = self.anchor.get(uid)
            if not old or old["age"] > q["age"] + 0.06:
                self.anchor[uid] = dict(
                    t=t,
                    age=q["age"],
                    x=b["footX"],
                    origin=q["x"],
                    initialized=q["age"] < 0.04,
                    speed=None,
                )
            else:
                delta = q["age"] - old["age"]
                if 0.004 < delta < 0.024:
                    old["speed"] = (
                        delta if old["speed"] is None else 0.74 * old["speed"] + 0.26 * delta
                    )
                old["age"] = q["age"]
        self.anchor = {k: v for k, v in self.anchor.items() if k in seen}
        if self.rising and (t - self.rising[0] > 41 or s["grounded"] and t - self.rising[0] > 6):
            self.rising = None

    def warnings(self, s, t):
        hints = config()
        out = []
        for a in entities(s):
            clip = a["clip"]
            p = hints["actors"].get(a["kind"], {}).get(clip)
            if not p or a["age"] is None or a["hp"] < 1:
                continue
            typ = p["type"]
            height = -a["dy"]
            if (height < -1.48 and typ != "stomp") or height > 4.7:
                continue
            face = a["face"]
            front = -face * a["dx"]
            velocity = face * s["vx"] / 60
            uid = a["uid"]
            phase = a["age"]
            pending = p.get("duration", 0)

            def warn(j, style, target, upper):
                if not -1 <= j <= 26:
                    return
                v = height + forecast_y(s, max(0, j), False, 0)
                if min(height, v) > upper + 0.04 or max(height, v) < -0.95:
                    return
                out.append(
                    dict(
                        uid=uid,
                        kind=a["kind"],
                        role=style,
                        eta=max(0, int(j)),
                        dx=round(a["dx"], 2),
                        dy=round(a["dy"], 2),
                        face=int(face),
                        goal=round(target, 2),
                        front=round(front, 2),
                    )
                )

            if typ == "stomp":
                j = p["arrival"] - round(phase * p["rate"])
                if abs(a["dx"]) < p["radius"] + p["speed"] * max(0, j) and -5.6 <= height <= 0.55:
                    # Position during the jump is not the landing plane.
                    height = 0
                    warn(j, typ, a["dx"], 3.06)
            if typ == "quake":
                j = p["trigger"] - round(phase * pending)
                if min(abs(front), abs(front + velocity * min(8, max(0, j)))) < p["radius"]:
                    warn(j, typ, a["dx"], p["vertical"])
            if typ == "charge":
                start = 1 + round((1 - phase) * pending) if pending else 0
                remain = p["advance"] if pending else round(p["advance"] * (1 - phase))
                for j in range(max(0, start), min(27, start + remain + 1)):
                    reach = front + velocity * min(8, j) - max(0, j - start) * p["speed"]
                    if abs(reach) < p["radius"]:
                        warn(j, typ, reach, 1.82)
                        break
            if typ == "rush":
                wait = round((1 - phase) * pending) if pending else 0
                if (
                    front < -0.40
                    or wait > 26
                    or (not pending and a["vx"] * face < 2 and phase > 0.002)
                ):
                    continue
                for j in range(max(0, wait), 27):
                    gap = front + velocity * min(10, j) - p["v"] * max(0, j - wait)
                    if -0.32 <= gap <= p["width"]:
                        warn(j, typ, gap, p["vertical"])
                        break
            if typ == "ripple":
                info = hints["ripple"]
                stage = round((phase - 1) * pending) if pending else round(phase * p["rate"])
                for i, tick in enumerate(info["start"], 1):
                    j = tick - stage
                    distance = info["stride"] * i
                    if abs(front + velocity * min(8, max(0, j)) - distance) <= info["extent"]:
                        warn(j, typ, distance, info["vertical"])
            if typ == "first":
                j = round((1 - phase) * pending)
                if -0.46 <= front + velocity * min(8, j) <= p["extent"]:
                    warn(j, typ, 2.0, p["vertical"])
            if typ == "follow":
                prev = self.anchor.get(uid)
                if not prev or not prev["initialized"] or not prev["speed"]:
                    continue
                if prev["speed"] > 0.012:
                    j = prev["t"] + p["remote"] - t
                    if abs(s["footX"] - prev["x"] + min(7, max(0, j)) * s["vx"] / 60) < 1.97:
                        warn(j, "marked", prev["x"] - s["footX"], 2.58)
                else:
                    j = prev["t"] + p["near"] - t
                    if -0.30 <= front + velocity * min(7, max(0, j)) <= 6.32:
                        warn(j, "second", front, 2.08)
            if typ == "series":
                for tick, span, high in p["windows"]:
                    j = tick - round(phase * p["rate"])
                    dist = front + velocity * min(6, max(0, j))
                    if (-span if tick > 100 else -0.86) <= dist <= span:
                        warn(j, "series", span, high)
        return sorted(out, key=lambda q: (q["eta"], q["role"] != "rush", abs(q["dx"])))

    def decide(self, s, t, d, a, prior):
        if (
            s["blocked"]
            or d["task"] != "fight"
            or prior[0] >= 96
            or "spring_transfer" in d
            or d.get("committed_drop")
            or d.get("crossing")
        ):
            return
        code, why, eta, urgent = prior
        if s["motionClip"] == "Skill" or (urgent and 6 <= code <= 8):
            return
        if s["motionClip"] == "Dash" and a.stride.protected and t < self.hold:
            return 0, "guard_heavy", 0, True
        if (
            self.rising
            and not s["grounded"]
            and not s["airJumpCount"]
            and s["motionClip"] != "Dash"
        ):
            start, k = self.rising
            if t - start >= 13 and -4 < s["vy"] < 4.1 and s["rays"][4] > 2.61:
                self.rising = None
                self.last = t
                return 3 + axis(k), "clear_charge_height", 0, True
        options = self.warnings(s, t)
        if not options:
            return
        q = options[0]
        d["heavy_impact"] = dict(actors=options[:4], prior=code, why=why)
        role = q["role"]
        due = q["eta"]
        if urgent and 0 < eta <= due and why not in ("edge_brake", "keep_landing"):
            return
        x, y = s["footX"], s["footY"]

        def clear(k, dist):
            end = x + k * min(dist, max(0.0, s["rays"][side(k)] - 0.33))
            return any(
                p.kind in (1, 2)
                and -0.33 < y - p.y < 3.28
                and p.inside(x, 0.16)
                and p.inside(end, -0.18)
                and not any(
                    r.kind == 4 and abs(r.y - p.y) < 0.91 and r.dx(end) < 0.4 for r in a.g.nodes
                )
                for p in a.g.nodes
            )

        toward = -q["face"]
        heading = a.stride.heading or s["facing"]
        age = t - a.stride.used
        rolling = s["motionClip"] == "Dash"
        available = s["dashReady"] and (not rolling or age >= 12)
        if rolling and a.stride.protected and age + due <= 12:
            return 0, "keep_heavy_cover", due, True
        if (
            role == "quake"
            and 7 <= due <= 13
            and not urgent
            and s["grounded"]
            and not rolling
            and s["rays"][4] > 2.83
            and t - self.last > 20
        ):
            self.last = t
            return 3, "vault_quake", due, True
        if role == "marked" and 11 <= due <= 25 and abs(q["goal"]) < 1.96:
            away = -sign(q["goal"])
            if not s["motionClip"] and s["rays"][side(away)] > 2.16 and clear(away, 1.89):
                return axis(away), "leave_mark", due, False
        if (
            role == "rush"
            and 9 <= due <= 19
            and available
            and heading != toward
            and clear(toward, 2.72)
            and s["rays"][side(toward)] > 1.82
        ):
            return axis(toward), "face_charge", due, False
        if 10 <= due <= 22 and code in (6, 7, 8, 12, 13, 14) and not urgent:
            return code % 3, "reserve_heavy", due, False
        if due <= 8 and available and s["rays"][side(heading)] > 1.12 and clear(heading, 2.72):
            if role != "rush" or heading == toward or due < 5:
                self.hold = t + 13
                return 6 + axis(heading), "cross_" + role, due, True
        can_jump = s["grounded"] and not rolling and t - self.last > 20 and s["rays"][4] > 3.13
        if can_jump and (
            (not available and 5 <= due <= 19)
            or (role == "rush" and heading != toward and 5 <= due <= 11)
        ):
            move = toward if clear(toward, 2.28) else 0
            if role == "rush" and s["rays"][4] > 4.50:
                self.rising = (t, move)
            self.last = t
            return 3 + axis(move), "rise_" + role, due, True
        if 12 <= code <= 14 and due <= 19:
            return code % 3, "delay_under_pressure", due, False
        return None
