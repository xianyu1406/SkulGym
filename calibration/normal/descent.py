"""Use vertical affordance when lateral exits from a one-way deck failed.
A speculative unobserved landing is not added to the graph as a fact.
"""

from terrain import axis, sign, side


class Descent:
    def __init__(self):
        self.started = None
        self.disabled = {}
        self.recent = []
        self.depart = None
        self.epoch = -999
        self.probe = None
        self.explored = {}
        self.direction_log = []
        self.last_probe = -100

    def act(self, s, t, d, o, owner):
        if not o or s["blocked"] or d.get("task") not in ("fight", "explore", "reward", "exit"):
            return
        g = owner.g
        x = s["footX"]
        y = s["footY"]
        if self.depart:
            face, base, at = self.depart
            if t - at > 52 or (s["grounded"] and t - at > 9):
                self.depart = None
            elif s["grounded"]:
                if t - at < 8:
                    return 97, "finish_descent_press"
            elif not s["grounded"]:
                # Interior clearance before steering below the shelf edge.
                if y > base - 1.5:
                    return 0, "clear_thin_deck"
                if y > o["y"] + 0.5 and s["rays"][side(face)] < 0.48:
                    return 0, "clear_low_wall"
                if y > o["y"] + 0.5:
                    return axis(o["dx"]), "toward_lower_goal"
                self.depart = None
        if not s["grounded"] or not g.current or o["dy"] > -1.8:
            return
        p = g.current
        if p.kind != 2 or p.span() < 0.63 or p.span() > 6.8:
            return
        if owner.f.last_damage != self.epoch:
            self.recent.clear()
            self.epoch = owner.f.last_damage
        self.recent = [r for r in self.recent if t - r[0] < 600]
        attempts = sum(
            1
            for a, b, h in self.recent
            if abs(b - x) < p.span() + 0.4 and abs(h - y) < 0.31 and t - a > 42
        )
        self.recent.append((t, x, y))
        landing = any(
            abs(yy - y) < 0.32 and abs(xx - x) < 1.4 and t - j > 40
            for (xx, yy), _, j, _ in g.crossings[-12:]
        )
        if not (attempts >= 4 or landing):
            return
        if (
            t - owner.f.last_damage < 184
            or self.disabled.get((round(y), round(p.center())), 0) > t
            or s["motionClip"]
        ):
            return
        if p.span() < 2.4 and abs(x - p.center()) > 0.24:
            return axis(p.center() - x), "align_descent"
        if any(q.kind == 4 and q.dx(x) < 0.47 and abs(q.y - y) < 0.88 for q in g.nodes):
            return
        self.disabled[(round(y), round(p.center()))] = t + 275
        self.depart = (sign(o["dx"]), y, t)
        owner.motion.reset_flight()
        owner.motion.flight.call = None
        owner.motion.last_launch = t
        return 96, "pass_through"

    def survey(self, s, t, d, goal, agent):
        # Repeated walks toward the horizontal projection of a lower goal
        # are not progress. Visit an observed, reachable lower shelf instead.
        if (
            not goal
            or d["task"] not in ("explore", "exit")
            or s["blocked"]
            or not s["cleared"]
            or s["enemyCount"]
            or goal.get("popup")
            or goal["dy"] > -5.6
            or d["base"] == 98
        ):
            self.probe = None
            self.direction_log.clear()
            return
        x, y = s["footX"], s["footY"]
        g = agent.g
        p = g.current
        if not self.probe:
            if not s["grounded"] or not p or p.kind != 1 or p.span() < 5.82:
                return
            code = d["base"]
            if code in (1, 2, 7, 8):
                k = -1 if code % 3 == 1 else 1
                self.direction_log = [r for r in self.direction_log if t - r[0] < 290]
                if not self.direction_log or k != self.direction_log[-1][2]:
                    self.direction_log.append((t, x, k))
            if (
                len(self.direction_log) < 3
                or t - agent.f.last_damage < 186
                or t - self.last_probe < 18
            ):
                return
            probes = []
            for k in (-1, 1):
                edge = p.edge(k)
                distance = (edge - x) * k
                if distance < -0.14 or (distance < 15.8 and s["rays"][side(k)] < distance - 0.12):
                    continue
                key = (round(edge * 2), round(p.y * 2), k)
                if self.explored.get(key, 0) > t:
                    continue
                for q in g.nodes:
                    if q.kind not in (1, 2) or q.span() < 1.25 or not 0.56 < p.y - q.y < 4.25:
                        continue
                    width = (q.center() - edge) * k
                    if not 0.46 < width < 5.05 or q.dx(edge) > 1.45:
                        continue
                    stop = q.secure(q.center(), 0.42)
                    if g.price(stop, q.y, t) >= 5.5:
                        continue
                    if any(
                        v.kind == 4 and v.inside(stop, 0.45) and abs(v.y - q.y) < 1 for v in g.nodes
                    ):
                        continue
                    old = sum(
                        1
                        for u, v, ts in g.safe[-70:]
                        if q.inside(u, 0.16) and abs(v - q.y) < 0.28 and t - ts < 550
                    )
                    merit = (
                        distance
                        + 0.4 * abs(stop - goal["x"])
                        + 0.15 * min(old, 10)
                        + g.price(stop, q.y, t)
                        - 12 * (q.kind == 2)
                    )
                    probes.append(
                        (
                            merit,
                            dict(
                                shelf=q,
                                origin=p,
                                edge=edge,
                                heading=k,
                                aim=stop,
                                start=t,
                                key=key,
                                back=False,
                                air=None,
                                arrival=None,
                                pressed=None,
                                last=-90,
                            ),
                        )
                    )
            if not probes:
                return
            self.probe = min(probes, key=lambda c: c[0])[1]
            agent.motion.reset_flight()
            agent.motion.flight.call = None
            g.pending = None
        r = self.probe
        d["lower_survey"] = r.copy()
        deck = r["origin"]
        floor = r["shelf"]
        k = r["heading"]
        edge = r["edge"]
        if t - r["start"] > 540 or y < floor.y - 1.34 and not r["pressed"]:
            self.explored[r["key"]] = t + 580
            self.probe = None
            return
        if r["pressed"]:
            if t - r["pressed"] > 89 or s["grounded"] and t - r["pressed"] > 7:
                self.explored[r["key"]] = t + 560
                self.probe = None
                return
            return 0, "hold_lower_descent"
        if r["back"]:
            if s["grounded"] and abs(y - deck.y) < 0.33 and deck.inside(x, 0.2):
                self.explored[r["key"]] = t + 910
                self.probe = None
                self.last_probe = t
                return
            if s["grounded"] and abs(x - edge) < 1.7 and s["rays"][4] > 2.69 and t - r["last"] > 14:
                r["last"] = t
                return 3 + axis(-k), "return_from_bay"
            return axis(-k), "return_to_shelf"
        if s["grounded"] and y < deck.y - 0.46:
            if r["arrival"] is None:
                r["arrival"] = t
            thin = [
                q
                for q in g.nodes
                if q.kind == 2
                and q.span() > 0.9
                and abs(y - q.y) < 0.22
                and q.dx(x) < 3
                and floor.inside(q.center(), 0.78)
            ]
            if thin:
                q = min(thin, key=lambda v: v.dx(x))
                if not q.inside(x, -0.25):
                    return axis(q.center() - x), "locate_thin_landing"
                if s["motionClip"]:
                    return 0, "release_above_landing"
                r["pressed"] = t
                return 96, "descend_after_probe"
            if abs(x - r["aim"]) > 0.29 and t - r["arrival"] < 35:
                return axis(r["aim"] - x), "probe_lower_shelf"
            if t - r["arrival"] >= 22:
                r["back"] = True
            return 0, "inspect_lower_shelf"
        if not s["grounded"]:
            return axis(r["aim"] - x, 0.18), "steer_into_bay"
        if (edge - x) * k < 0.73 and s["rays"][4] > 3.36 and t - r["last"] > 34:
            r["last"] = t
            return 3 + axis(k), "clear_bay_edge"
        return axis(k), "commit_lower_edge"
