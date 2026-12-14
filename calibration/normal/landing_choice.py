"""Recovery proposal for a target standing beside a repeatedly activated spring."""

from collections import deque

from terrain import axis, entities, side, sign


class SpringLanding:
    def __init__(self):
        self.impulses = deque(maxlen=12)
        self.anchors = deque(maxlen=12)
        self.route = None
        self.retry = {}
        self.last_lift = -100
        self.last_attack = -200
        self.side = None

    def tick(self, b, s, t, event):
        if event["dealt"] or event["deaths"]:
            self.impulses.clear()
            self.side = None
        if s["vy"] >= 18.0 and b["vy"] < 3.0:
            self.impulses.append((t, b["footX"], b["footY"]))
            self.anchors.append((t, b["footX"], b["footY"], s["vy"]))

    def guide(self, s, t, d, o, agent):
        if (
            not o
            or d.get("task") != "fight"
            or s["grounded"]
            or s["vy"] > -1
            or o["dy"] > -0.27
            or o["dy"] < -7.7
            or abs(o["dx"]) > 4.1
            or s["motionClip"] in ("Dash", "Skill")
        ):
            return
        if len(self.impulses) < 2:
            return
        recent = [
            p
            for p in self.impulses
            if t - p[0] <= 396 and abs(p[1] - o["x"]) < 3 and abs(p[2] - o["y"]) < 1.04
        ]
        if len(recent) < 2:
            return
        x = s["footX"]
        g = agent.g
        landing = g.find(o["x"], o["y"], 0.46, 0.56)
        if not landing or landing.kind != 2:
            return
        pad = next(
            (
                p
                for p in g.nodes
                if p.kind == 4 and p.dx(o["x"]) < 1.3 and abs(p.y - landing.y) < 1.12
            ),
            None,
        )
        if not pad:
            return
        viable = []
        for direction in (-1, 1):
            aim = pad.edge(direction) + direction * 0.76
            if not landing.inside(aim, -0.24):
                continue
            bias = 0.55 if self.side and direction != self.side else 0.0
            cost = g.price(aim, landing.y, t) + abs(aim - x) * 0.38 + abs(o["x"] - aim) + bias
            viable.append((cost, direction, aim))
        if not viable:
            return
        cost, k, aim = min(viable)
        self.side = k
        d["alternate_pad"] = dict(
            repeats=len(recent), offset=round(aim - x, 3), landing=landing, pad=pad
        )
        if (
            abs(o["dx"]) < 1.47
            and o["dx"] * s["facing"] > -0.15
            and 0.75 <= -o["dy"] < 2.17
            and s["vy"] < -5.8
            and not s["motionClip"]
            and t - self.last_attack > 27
        ):
            self.last_attack = t
            return 9 + axis(o["dx"], 0.14), "strike_above_spring"
        return axis(aim - x, 0.105), "land_beside_spring"

    def lifts(self, g, t):
        # Two accessible shelves in a continuous opening. Require at least one
        # confirmed impulse or paired thin surfaces at both launch heights.
        for low in g.nodes:
            if low.kind not in (2, 4) or not 0.53 < low.span() < 2.35:
                continue
            x = low.center()
            confirmed = any(
                low.inside(a, 0.26) and abs(low.y - b) < 0.74 for _, a, b, _ in self.anchors
            )
            tandem = any(
                p.kind in (1, 2) and 0.32 < low.y - p.y < 0.75 and p.inside(x, 0.17)
                for p in g.nodes
            )
            if not confirmed and not tandem:
                continue
            for high in g.nodes:
                h = high.y - low.y
                if high.kind not in (2, 4) or high.span() > 2.72 or high.span() < 0.42:
                    continue
                if not 5.38 < h < 9.40:
                    continue
                dx = high.center() - x
                if abs(dx) > 1.2:
                    # At the slower observed running speed an impulse plus
                    # an air jump covers about 5.5 units horizontally. Require
                    # real lower-spring evidence and clearance along the arc.
                    if not confirmed or abs(dx) > 5.56 + high.span() * 0.2:
                        continue
                    if any(
                        g.headroom(x + dx * f, low.y) < h * min(1.0, 2 * f) + 0.9
                        for f in (0.17, 0.33, 0.5, 0.75, 1.0)
                    ):
                        continue
                    if any(
                        min(high.center(), x) < wall / 10 < max(high.center(), x)
                        and any(low.y + 0.88 < mark / 10 < high.y + 0.72 for mark in samples)
                        for wall, samples in g.wall.items()
                    ):
                        continue
                if not confirmed and not any(
                    p.kind == 2 and 0.37 < high.y - p.y < 0.75 and p.inside(high.center(), 0.26)
                    for p in g.nodes
                ):
                    continue
                if g.headroom(x, low.y) < h + 0.9:
                    continue
                key = (round(x), round(low.y))
                if self.retry.get(key, 0) > t:
                    continue
                yield dict(low=low, high=high, key=key, confirmed=confirmed)

    def elevated_pad(self, s, t, g, o):
        # A narrow contact surface just above a wider one-way base may
        # launch us toward a higher, off-axis floor. It remains a hypothesis
        # until the vertical velocity impulse is actually seen.
        x, y = s["footX"], s["footY"]
        for pad in g.nodes:
            if pad.kind not in (2, 4) or not 0.58 < pad.span() < 2.0:
                continue
            if not -0.32 < pad.y - y < 3.5 or pad.dx(x) > 16:
                continue
            if not any(
                p.kind == 2
                and p.span() >= pad.span() + 0.75
                and 0.32 < pad.y - p.y <= 0.70
                and p.inside(pad.center(), -0.34)
                for p in g.nodes
            ):
                continue
            if g.headroom(pad.center(), pad.y) < 6.8 or o["y"] - pad.y < 4.8:
                continue
            key = (round(pad.center()), round(pad.y))
            if self.retry.get(key, 0) > t:
                continue
            confirmed = any(
                abs(z[2] - pad.y) < 0.28 and pad.inside(z[1], 0.22) for z in self.anchors
            )
            if any(
                q["hp"] >= 1 and q["y"] < pad.y + 2.65 and abs(q["y"] - y) < 4.0
                for q in entities(s)
            ):
                continue
            for landing in g.nodes:
                if (
                    landing.kind not in (1, 2)
                    or not 2.1 < landing.y - pad.y < 6.76
                    or landing.span() < 2.0
                ):
                    continue
                dist = landing.dx(pad.center())
                if not 1.1 < dist < 6.1 or landing.y > o["y"] + 0.31:
                    continue
                if landing.dx(o["x"]) > pad.dx(o["x"]) + 1.6:
                    continue
                aim = landing.secure(pad.center(), 1.25)
                if g.price(aim, landing.y, t) > 2.22:
                    continue
                yield (
                    abs(x - pad.center()) + dist + landing.dx(o["x"]) * 0.3,
                    dict(
                        low=pad,
                        high=landing,
                        key=key,
                        confirmed=confirmed,
                        side_launch=True,
                        aim=aim,
                    ),
                    None,
                )

    def relay(self, s, t, d, o, agent):
        if (
            not o
            or d["task"] not in ("fight", "exit", "explore", "reward")
            or s["blocked"]
            or o.get("popup")
        ):
            self.route = None
            return
        x = s["footX"]
        y = s["footY"]
        g = agent.g
        # Fight current threats rather than abandoning them for a global goal.
        nearby = any(
            q["hp"] >= 1 and abs(q["dx"]) < 3.5 and abs(q["dy"]) < 1.65 for q in entities(s)
        )
        if nearby:
            self.route = None
            return
        if not self.route:
            if o["dy"] < 4.95 or t - max(agent.started or 0, agent.f.last_damage) < 84:
                return
            paths = []
            for cand in self.lifts(g, t):
                lo, hi = cand["low"], cand["high"]
                if not -1.3 < y - lo.y < 4.47 or o["y"] < hi.y - 0.2:
                    continue
                if lo.dx(x) > 24 or g.price(lo.center(), lo.y, t) > 2.7:
                    continue
                # A route through the air is only considered if the player
                # actually launched or is approaching on measured ground.
                launch = next(
                    (
                        z
                        for z in reversed(self.anchors)
                        if t - z[0] <= 51 and abs(z[2] - lo.y) < 0.75 and lo.inside(z[1], 0.4)
                    ),
                    None,
                )
                if not s["grounded"] and not launch:
                    continue
                if any(
                    a["hp"] >= 1 and -1.64 < a["y"] - lo.y < 3.3 and not a["immune"]
                    for a in entities(s)
                ):
                    continue
                paths.append(
                    (lo.dx(x) + 0.22 * hi.dx(o["x"]) - cand["confirmed"] * 4, cand, launch)
                )
            if (
                not paths
                and s["grounded"]
                and t - max(agent.started or 0, agent.f.last_damage) > 228
                and getattr(agent, "options", {}).get("step_spring")
            ):
                paths.extend(self.elevated_pad(s, t, g, o))
            if not paths:
                return
            _, pick, initial = min(paths, key=lambda r: r[0])
            self.route = pick | dict(
                start=t,
                progress=t,
                distance=100.0,
                lift=initial[0] if initial else None,
                second=None,
            )
            agent.motion.reset_flight()
            agent.motion.flight.call = None
            g.pending = None
        r = self.route
        lo, hi = r["low"], r["high"]
        # Reassign on each measured impulse. A visible spring graphic by
        # itself never certifies a successful takeoff.
        if self.anchors:
            peak, px, py, _speed = self.anchors[-1]
            if peak >= r["start"]:
                if abs(py - lo.y) < 0.96 and lo.inside(px, 0.55):
                    r["lift"] = peak
                if abs(py - hi.y) < 1.12 and hi.inside(px, 0.55):
                    r["second"] = peak
        if t - r["start"] > 630 or y < lo.y - 3.11 or o["y"] < hi.y - 1.2:
            self.retry[r["key"]] = t + 230
            self.route = None
            return
        d["spring_transfer"] = r.copy()
        if r.get("side_launch") and r["lift"] is not None:
            if s["grounded"] and t - r["lift"] > 8:
                self.retry[r["key"]] = t + 190
                self.route = None
                return
            if t - r["lift"] > 100:
                self.route = None
                return
            gap = r["aim"] - x
            k = sign(gap)
            if s["motionClip"] == "Dash":
                return axis(gap, 0.31), "ride_to_deck"
            if (
                s["vy"] < -2.0
                and 0.24 < y - hi.y < 2.35
                and abs(gap) > 2.5
                and s["facing"] == k
                and s["rays"][side(k)] > 3.1
                and s["dashReady"]
                and not r.get("impulse_dash")
            ):
                r["impulse_dash"] = t
                return 6 + axis(gap), "ride_to_deck"
            if (
                s["vy"] < -1.5
                and y - hi.y < 1.45
                and hi.dx(x) > 1.24
                and not s["airJumpCount"]
                and s["rays"][4] > 2.51
                and t - self.last_lift > 15
            ):
                self.last_lift = t
                return 3 + axis(gap), "align_after_boost"
            return axis(gap, 0.26), "launch_toward_deck"
        if (
            r.get("side_launch")
            and not s["grounded"]
            and y < lo.y + 0.22
            and abs(x - lo.center()) < 1.58
        ):
            if (
                s["vy"] <= 3.6
                and not s["airJumpCount"]
                and s["rays"][4] > 2.60
                and t - self.last_lift > 12
            ):
                self.last_lift = t
                return 3 + axis(lo.center() - x, 0.15), "reach_pad_surface"
            return axis(lo.center() - x, 0.15), "align_pad_surface"
        if r["second"] is not None:
            if (s["grounded"] and t - r["second"] > 9) or t - r["second"] > 116:
                self.route = None
                return
            k = sign(o["dx"])
            if s["rays"][side(k)] > 1.12 and (y > hi.y + 3.8 or y >= o["y"] - 0.26):
                if (
                    s["vy"] < 2.2
                    and not s["airJumpCount"]
                    and s["rays"][4] > 2.6
                    and y < o["y"] + 0.26
                    and t - self.last_lift > 11
                ):
                    self.last_lift = t
                    return 3 + axis(o["dx"]), "lift_beyond_shelf"
                if (
                    s["vy"] < -2.1
                    and 0.58 < y - o["y"] < 3.5
                    and s["facing"] == k
                    and abs(o["dx"]) > 3.8
                    and s["dashReady"]
                    and s["motionClip"] != "Dash"
                    and s["rays"][side(k)] > 3.0
                    and not r.get("impulse_dash")
                ):
                    r["impulse_dash"] = t
                    return 6 + axis(o["dx"]), "clear_launch_lip"
                return axis(o["dx"], 0.25), "cross_shaft_lip"
            if (
                s["vy"] < 1.9
                and not s["airJumpCount"]
                and s["rays"][4] > 2.53
                and t - self.last_lift > 11
            ):
                self.last_lift = t
                return 3, "lift_in_column"
            return axis(hi.center() - x, 0.24), "hold_upper_column"
        if r["lift"] is not None:
            if s["grounded"] and t - r["lift"] > 10 and y < hi.y - 0.3:
                self.retry[r["key"]] = t + 128
                self.route = None
                return
            if t - r["lift"] > 135:
                self.route = None
                return
            dx = hi.center() - x
            k = axis(dx, 0.17)
            if (
                not s["grounded"]
                and s["vy"] < 3.33
                and not s["airJumpCount"]
                and s["rays"][4] > 2.48
                and y < hi.y + 0.35
                and t - self.last_lift >= 12
            ):
                self.last_lift = t
                return 3 + k, "relay_double"
            if s["grounded"] and y > hi.y - 0.3 and t - self.last_lift > 16:
                self.last_lift = t
                return 3 + k, "probe_upper_spring"
            return k, "align_next_spring"
        delta = lo.center() - x
        if abs(delta) < r["distance"] - 0.22:
            r.update(progress=t, distance=abs(delta))
        if t - r["progress"] > 112:
            self.retry[r["key"]] = t + 232
            self.route = None
            return
        k = sign(delta)
        step = axis(delta, 0.18)
        ahead = s["rays"][side(k)]
        if abs(delta) < 0.35:
            if s["grounded"] and t - self.last_lift > 14 and s["rays"][4] > 2.28:
                self.last_lift = t
                return 3, "probe_spring"
            return step, "balance_spring"
        # Cross a short solid step or hop onto a thin launcher.
        block = ahead < min(abs(delta) - 0.1, 1.7) or (abs(delta) < 1.67 and lo.y - y > 0.20)
        if (
            block
            and s["rays"][4] > 2.50
            and t - self.last_lift > 11
            and (s["grounded"] or (s["vy"] < 2.1 and not s["airJumpCount"]))
        ):
            self.last_lift = t
            return 3 + step, "approach_launch_step"
        if ahead < 0.33 and s["grounded"] and s["rays"][4] < 1.7:
            self.retry[r["key"]] = t + 240
            self.route = None
            return
        return step, "approach_launch_column"
