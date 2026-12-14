"""Identify a traveling sequence of real, individually rising projectiles.
Inputs are local projectile observations only. No map IDs or emission schedules.
"""

from collections import deque

from terrain import axis, side, sign


class Ripples:
    def __init__(self):
        self.live = set()
        self.sources = deque(maxlen=60)
        self.fronts = []
        self.until = -5
        self.pause = -9
        self.crossing = None

    def observe(self, s, t):
        live = set()
        self.fronts = [f for f in self.fronts if t - f["at"] <= 16]
        for p in s["orbs"]:
            if p["src"] == s["playerId"] or abs(p["vx"]) > 0.035 or p["vy"] < 0.095:
                continue
            x, y = p["x"], p["y"]
            live.add(p["id"])
            if p["id"] in self.live:
                continue
            # Match successive launches at similar heights. A single projectile
            # cannot justify moving the player in anticipation of an unseen row.
            for at, x0, y0, vy, source in reversed(self.sources):
                if t - at > 16:
                    break
                if (
                    t - at < 5
                    or p["src"] == source
                    or abs(y - y0) > 0.44
                    or abs(vy - p["vy"]) > 0.018
                ):
                    continue
                delta = x - x0
                if not 0.68 < abs(delta) < 1.48:
                    continue
                v = delta / (t - at)
                if not 0.079 < abs(v) < 0.19:
                    continue
                self.fronts = [
                    f
                    for f in self.fronts
                    if not (abs(f["x"] - x0) < 0.48 and abs(f["y"] - y0) < 0.58)
                ]
                self.fronts.append(
                    dict(at=t, x=x, y=y, vy=p["vy"], wave=v, p=p["id"], previous=source)
                )
                break
            self.sources.append((t, x, y, p["vy"], p["src"]))
        self.live = live

    def danger(self, s, t):
        x, y = s["footX"], s["footY"]
        pending = []
        for f in self.fronts:
            vertical = y + 0.49 - f["y"]
            if not 0.14 < vertical < 4.2:
                continue
            lead = vertical / f["vy"] + (x - f["x"]) / f["wave"] - (t - f["at"])
            if -8 <= lead <= 20:
                pending.append((lead, f))
        return min(pending, key=lambda v: abs(3 - v[0])) if pending else None

    def committed(self, s, t, d, a, vote):
        x, y = s["footX"], s["footY"]
        if self.crossing:
            at, origin, k = self.crossing
            if (
                t - at > 16
                or (x - origin) * k >= 1.62
                or s["rays"][side(k)] < 0.63
                or (s["grounded"] and t - at > 6)
                or s["motionClip"] == "Skill"
            ):
                self.crossing = None
            elif s["motionClip"] == "Dash":
                return 0, "finish_wave_cross", 0, True
            elif not (vote[3] and 6 <= vote[0] <= 8):
                return axis(k), "continue_wave_cross", 0, True
        risk = self.danger(s, t)
        if not risk or t < self.pause or s["motionClip"] in ("Skill", "Dash"):
            return
        lead, f = risk
        if not 2.2 < lead < 19.2:
            return
        k = -sign(f["wave"])
        if s["rays"][side(k)] < 1.61 or s["rays"][4] < 2.97:
            return
        support = next(
            (
                p
                for p in a.g.nodes
                if p.kind in (1, 2)
                and -0.26 < y - p.y < 2.92
                and p.inside(x, -0.14)
                and p.inside(x + 1.72 * k, -0.25)
            ),
            None,
        )
        if not support:
            return
        if any(
            p.kind == 4 and p.dx(x + 1.43 * k) < 0.48 and abs(p.y - support.y) < 0.8
            for p in a.g.nodes
        ):
            return
        if any(
            z["role"] == "points"
            and z["left"] < x + 1.2 * k < z["right"]
            and abs(0.5 * (z["top"] + z["bottom"]) - support.y) < 1.3
            and t - seen < 42
            for seen, z in a.surface_monitor.known.values()
        ):
            return
        ready = s["grounded"] or (s["vy"] < -1.0 and not s["airJumpCount"])
        if not ready or (vote[3] and 6 <= vote[0] <= 8):
            return
        d["traveling_floor"] = dict(
            lead=round(lead, 2), against=k, source=f["p"], position=x, prior=vote[0]
        )
        self.crossing = (t, x, k)
        self.pause = t + 42
        if (
            2.2 < lead <= 8
            and s["dashReady"]
            and (a.stride.heading or s["facing"]) == k
            and support.inside(x + 2.68 * k, -0.22)
        ):
            self.until = t + 12
            return 6 + axis(k), "burst_across_wave", round(lead), True
        return 3 + axis(k), "jump_across_wave", round(lead), True

    def cross(self, s, t, d, a, vote):
        if a.options.get("wave_cross"):
            choice = self.committed(s, t, d, a, vote)
            if choice:
                return choice
        if t < self.until and s["motionClip"] == "Dash" and a.stride.protected:
            return 0, "through_wave", 0, True
        hazard = self.danger(s, t)
        if not hazard or s["motionClip"] == "Skill":
            return
        lead, f = hazard
        k = -sign(f["wave"])
        d["wave_front"] = dict(f, lead=round(lead, 2), against=k)
        if s["motionClip"] == "Dash":
            if a.stride.protected:
                return 0, "through_wave", 0, True
            return
        if not s["grounded"] or not a.g.current:
            return
        if t < self.pause:
            return
        x, y = s["footX"], s["footY"]
        deck = a.g.current
        if (
            deck.kind not in (1, 2)
            or s["rays"][side(k)] < 1.4
            or not deck.inside(x + k * 1.05, -0.25)
        ):
            return
        if a.g.price(x + k, y, t) > 2.5:
            return
        if -4 < lead < 12 and (a.stride.heading or s["facing"]) == k and s["dashReady"]:
            stop = x + k * min(2.61, s["rays"][side(k)] - 0.33)
            if deck.inside(stop, -0.21) and a.g.price(stop, y, t) < 2.42:
                self.until = t + 13
                self.pause = t + 24
                return 6 + axis(k), "cross_wave", max(0, int(lead)), True
        if lead < 12:
            # Avoid running alongside the wave. Separate quickly, keeping
            # individual hazards and ledge braking in the arbitration.
            if vote[3] and 3 <= vote[0] <= 8:
                return
            return axis(k), "separate_wave", max(0, int(lead)), False
