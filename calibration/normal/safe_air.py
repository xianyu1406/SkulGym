"""Low clearances, broad pits and physical landings.
Interventions use remeasured local geometry on each decision and expire on contact.
"""

from terrain import side, axis, sign
from overhead import features


class FlightGuard:
    def __init__(self):
        self.last = -200
        self.action = None
        self.goal = None
        self.upper = []
        self.lower = []
        self.last_ground = None
        self.floor_plan = None

    def observe(self, s, t, ledger, known):
        x, y = s["footX"], s["footY"]
        if s["grounded"]:
            self.last_ground = (x, y)
            self.action = None
            self.floor_plan = None
        for q in ledger["contacts"]:
            # Neither a hidden object layer nor pre-existing map annotations
            # are supplied. Use the impact point if a fixed source is unknown.
            if not (
                q["damage"] > 0
                and q["move"] == 0
                and q["shot"] == 0
                and q["channel"] == "Ranged"
                and q["uid"] not in known
            ):
                continue
            z = q["event_y"] - y
            if 0.99 < z < 2.64 and s["vy"] > -6 and not s["grounded"]:
                self.upper.append((x, y + 1.55, t))
            elif -1.64 < z < 0.35:
                self.lower.append((x, y, t))

    def corridor(self, s, g, a, k):
        x = s["footX"]
        y = s["footY"]
        span = min(2.55, s["rays"][side(k)] - 0.36)
        if span < 0.42:
            return
        stop = x + k * span
        top = [
            p
            for p in g.nodes
            if p.kind in (1, 2) and p.inside(stop, 0.48) and -5.1 < p.y - y < 0.17
        ]
        if not top:
            return
        level = max(top, key=lambda v: v.y)
        return stop, level

    def choose(self, s, t, d, agent, old):
        cmd, reason, eta, impact = old
        if (
            s["grounded"]
            or d.get("task") not in ("fight", "explore", "exit", "reward", "gear")
            or s["blocked"]
        ):
            return old
        x, y = s["footX"], s["footY"]
        observation = features(s, d)
        up = observation["up"]
        down = observation["down"]
        dx = observation["dx"]
        dy = observation["dy"]
        v = s["vy"]
        if (
            impact
            or 0 < eta <= 10
            or reason in ("hold", "complete_evasion", "finish_guard", "air_cover")
        ):
            return old
        if s["motionClip"] == "Dash":
            if self.action and t - self.last < 14:
                aim = self.goal
                if (
                    t - self.last >= 4
                    and aim is not None
                    and (aim - x) * s["facing"] < 0.24
                    and up > 1.86
                    and down < 2.1
                ):
                    self.action = None
                    return 9, "settle_dash", eta, False
                return 0, "glide_clear", eta, False
            return old
        if s["motionClip"] == "Skill":
            return old
        g = agent.g
        legal = s["dashReady"] and t - agent.motion.flight.last > 14 and t - self.last >= 22
        if dx is None:
            if d.get("nav") not in ("locate_open_end", "continue_over_lip", "clear_edge"):
                return old
            dx = 0.0
            dy = 0.0
        if d["nav"] in ("fly_double", "extend", "preserve_height") and 3 <= cmd <= 5 and dy <= 0.13:
            # A full second jump reaches the roof when a natural landing is
            # already feasible. Account for deck thickness at the touchdown tick.
            apx = 2.41
            risk = up < apx + 1.72 or any(
                abs(xx - x) < 2.2 and 0 < yy - y < 4.6 for xx, yy, _ in self.upper
            )
            foot = down <= 0.38 or abs(down + dy) < 0.28
            if risk and foot and abs(dx) < 1.3 and v < 1.8:
                return axis(dx, 0.09), "land_below_roof", eta, False
        if (
            legal
            and observation["ceiling"]
            and v > 2.4
            and up > 1.50
            and dy < 0.65
            and not 6 <= cmd <= 8
            and 0 <= cmd < 6
        ):
            # An air dash cancels ascent. Do not choose a side with no support
            # unless it is needed to escape a previously measured impact site.
            runs = []
            for k in (-1, 1):
                result = self.corridor(s, g, observation, k)
                if not result:
                    continue
                stop, platform = result
                error = abs(x + dx - stop)
                if error > abs(dx) + 0.86 and abs(dx) > 1.15:
                    continue
                penalty = abs(y + dy - platform.y) + 0.48 * (s["facing"] != k)
                risk = g.price(stop, platform.y, t)
                if risk > 2.4:
                    continue
                runs.append((error + penalty + 1.5 * risk, k))
            if runs:
                k = min(runs)[1]
                self.last = t
                self.goal = x + dx
                self.action = "ceiling"
                d["overhead"] = observation
                return 6 + axis(k), "limit_ascent", eta, False
        # Preserve outward travel past an observed drop. Turning toward the
        # goal below and behind the lip repeated the same impact on the way down.
        destination = (d.get("path") or {}).get("destination")
        if (
            d.get("nav") in ("locate_open_end", "continue_over_lip", "clear_edge")
            and destination
            and destination[1] < y - 3.6
        ):
            k = sign(s["vx"]) if abs(s["vx"]) > 1 else s["facing"]
            if (
                legal
                and v < -2.0
                and 0.58 < down < 2.26
                and s["rays"][side(k)] > 3.1
                and (s["facing"] == k)
                and t - agent.motion.flight.last >= 18
            ):
                self.last = t
                self.goal = None
                self.action = "escape"
                return 6 + axis(k), "over_clearance", eta, False
            return old
        # A shallow path through a depressed strip can be an inferred crossing,
        # not a necessary destination. Seek the opposite reachable rim when
        # the live goal is beyond it at a greater elevation.
        if v < -6.5 and 0.26 < down < 3.35 and d.get("path"):
            target = d["path"].get("destination")
            if target:
                tx, ty = target
                k = sign(tx - x)
                level = y - down
                destination_above = ty - level
                at_risk = any(
                    t - j < 2400 and abs(q - level) < 1.36 and abs(a - x) < 5
                    for a, q, j in self.lower
                )
                trough = (
                    self.last_ground
                    and self.last_ground[1] - level > 2.5
                    and destination_above > 1.66
                )
                if (at_risk or trough) and destination_above > 1.32 and (tx - x) * k > 2.36:
                    sills = [
                        n
                        for n in g.nodes
                        if n.kind in (1, 2)
                        and (n.edge(-k) - x) * k > 0.28
                        and n.dx(x) < 5.6
                        and n.y - level > 1.65
                        and n.y - y < 2.28
                        and n.span() > 1.2
                    ]
                    if sills:
                        best = min(sills, key=lambda n: n.dx(x) + abs(n.y - ty) * 0.65)
                        if (
                            s["airJumpCount"] == 0
                            and up > 4.05
                            and best.y - y < 2.28
                            and t - agent.motion.last_launch >= 10
                        ):
                            agent.motion.leg = None
                            agent.motion.flight.call = None
                            agent.motion.last_launch = t
                            self.floor_plan = (best, k, t)
                            return 3 + axis(k), "skip_depression", eta, False
                        if legal and abs(best.y - y) < 0.23 and best.dx(x) < 2.72:
                            self.last = t
                            self.goal = best.secure(x)
                            self.action = "cross"
                            return 6 + axis(k), "reach_rim", eta, False
        return old

    def steer(self, s, t, owner):
        if not self.floor_plan:
            return
        p, k, started = self.floor_plan
        dy = p.y - s["footY"]
        dx = p.secure(s["footX"], 0.82) - s["footX"]
        if s["grounded"] or dy > 2.45 or t - started > 93 or (s["vy"] < 0 and dy > 0.3):
            self.floor_plan = None
            return
        if s["motionClip"] == "Dash":
            return 0, "continue_crossing"
        if (
            s["dashReady"]
            and s["facing"] == k
            and abs(dx) > 2.65
            and dy < -0.10
            and s["vy"] < 2.6
            and s["rays"][side(k)] > 2.6
            and t - owner.motion.flight.last > 12
        ):
            self.last = t
            self.goal = s["footX"] + dx
            self.action = "cross"
            return 6 + axis(k), "reach_rim"
        return axis(dx, 0.12), "beyond_pit"

    def recovery(self, s, t, owner):
        """Escape repeated environmental contacts by climbing to a measured
        neighbouring deck. Route search resumes beyond the hazardous lip."""
        g = owner.g
        x = s["footX"]
        y = s["footY"]
        p = getattr(self, "climb", None)
        if p is None and s["grounded"] and g.current:
            recent = [
                (a, q, j)
                for a, q, j in self.lower
                if 0 <= t - j < 172 and abs(q - y) < 1.12 and abs(a - x) < 5.9
            ]
            if len(recent) < 2:
                return
            candidates = []
            for m in g.nodes:
                h = m.y - y
                if m.kind not in (1, 2) or not 0.68 < h < 4.56 or m.span() < 1.16:
                    continue
                for k in (-1, 1):
                    edge = m.edge(-k)
                    if abs(x - edge) > 4.1:
                        continue
                    aim = m.secure(edge, 1.02)
                    if g.price(aim, m.y, t) > 2.5:
                        continue
                    for reach in (1.28, 0.9, 1.64):
                        takeoff = edge - k * reach
                        if (
                            not g.current.inside(takeoff, -0.11)
                            or g.headroom(takeoff, y) < h + 1.05
                        ):
                            continue
                        if abs(takeoff - x) > 4.8:
                            continue
                        candidates.append((abs(takeoff - x) + abs(aim - x), m, k, takeoff, aim))
            if candidates:
                _, m, k, takeoff, aim = min(candidates, key=lambda q: q[0])
                self.climb = p = dict(landing=m, k=k, takeoff=takeoff, aim=aim, at=t, last=None)
        if not p:
            return
        m = p["landing"]
        k = p["k"]
        if t - p["at"] > 155 or y < m.y - 5.12:
            self.climb = None
            return
        if s["grounded"] and abs(y - m.y) < 0.36:
            if (x - m.edge(-k)) * k < min(3.4, m.span() - 0.53) and s["rays"][side(k)] > 0.7:
                return axis(k), "leave_hazard"
            self.climb = None
            return
        if s["grounded"]:
            if p["last"] and t - p["last"] > 9:
                self.climb = None
                return
            if s["motionClip"]:
                return 0, "release_trap"
            dx = p["takeoff"] - x
            if abs(dx) > 0.23:
                return axis(dx), "line_up_escape"
            p["last"] = t
            owner.motion.reset_flight()
            owner.motion.flight.call = None
            return 3, "exit_low_pit"
        if p["last"] is None:
            return
        digit = axis(p["aim"] - x, 0.14)
        if t - p["last"] < 8:
            digit = 0
        if (
            t - p["last"] >= 12
            and s["airJumpCount"] == 0
            and s["vy"] <= 3.44
            and m.y - y > 0.15
            and s["rays"][4] > 1.42
        ):
            return 3 + digit, "escape_overhang"
        return digit, "escape_target"
