"""Temporary movement goals from surface visibility, not scene labels.
The outer director retains the combat intent and the defensive arbiter can always interrupt.
"""

from terrain import sign, axis, side, entities, Link, Deck, spans
from gap import candidate as switchback


class Survey:
    def __init__(self):
        self.commit = None
        self.pending = None
        self.denied = {}
        self.routes = []
        self.begin = None
        self.latest = -1000
        self.last_goal = None
        self.coverage = {}

    def receipt(self, b, s, t, ev):
        if self.begin is None:
            self.begin = t
        if ev["dealt"] > 0 or ev["deaths"]:
            self.commit = None
            self.latest = t
        if s["grounded"]:
            grid = round(s["footX"] / 1.2), round(s["footY"] * 1.5)
            self.coverage[grid] = t

    def clear(self, t, failed):
        if self.commit:
            self.denied[tuple(self.commit["tag"])] = t + (364 if failed else 84)
        self.commit = None

    def select(self, s, t, o, known, agent):
        if s["blocked"] or not s["grounded"]:
            return
        g = agent.g
        p = g.current
        x, y = s["footX"], s["footY"]
        if not p or p.kind == 4:
            return
        dx, dy = o["dx"], o["dy"]
        if abs(dy) < 1.3 and abs(dx) < 4.5:
            self.clear(t, False)
            return
        if any(a["hp"] >= 1 and abs(a["dx"]) < 3.6 and abs(a["dy"]) < 1.38 for a in entities(s)):
            self.commit = None
            return
        # Never interrupt a measured stair to an observed opponent for a
        # speculative high point across the room. Avoid pursuing a falling
        # or airborne actor as evidence of a solid destination.
        if (
            o.get("uid")
            and dy > 1.75
            and abs(o.get("vy", 0)) < 0.3
            and t - max(self.latest, self.begin or 0) > 96
        ):
            stand = g.find(o["x"], o["y"], 0.37, 0.37)
            if stand in known and stand != p:
                path = known[stand][2]
                if 1 <= len(path) <= 4 and all(
                    e.mode in ("rise", "walk")
                    and e.dst.kind in (1, 2)
                    and e.risk < 1.91
                    and g.ban.get(e.key(), 0) <= t
                    and g.edge_errors[e.key()] < 2
                    and (e.target - x) * dx >= -0.41
                    for e in path
                ):
                    self.clear(t, False)
                    self.last_goal = "measured_ascent"
                    return path
        if (
            p.kind == 1
            and dy > 4.6
            and abs(dx) > 2.4
            and t - max(self.latest, self.begin or 0) > 210
        ):
            k = sign(dx)
            edge = p.edge(k)
            dist = (edge - x) * k
            horizontal = s["rays"][side(k)]
            # Low vertical face plus a gap above, seen from the current floor.
            # Verify step clearance, extrapolate the short unseen rim only once.
            if abs(horizontal - dist) < 0.49 and 0.28 < dist < 13.9 and (o["x"] - edge) * k > 0.75:
                levels = g.wall.get(round(edge * 10), ())
                top = max(
                    (
                        hi / 10
                        for lo, hi in spans(levels, 4)
                        if lo / 10 < y + 0.65 and hi / 10 >= y + 0.75
                    ),
                    default=y,
                )
                if (
                    1.0 < top - y <= 4.25
                    and g.headroom(edge - 0.64 * k, y) > top - y + 0.86
                    and g.headroom(edge + 0.71 * k, y) > top - y + 0.85
                ):
                    dest = edge + k * 1.0
                    shelf = Deck(dest - 0.8, dest + 0.8, top, 5)
                    test = Link(
                        p,
                        shelf,
                        "rise",
                        edge - 0.56 * k,
                        dest,
                        40 + dist * 11,
                        g.price(dest, top, t),
                        0.45,
                    )
                    if (
                        test.risk < 1.8
                        and g.ban.get(test.key(), 0) <= t
                        and g.edge_errors[test.key()] < 2
                    ):
                        self.commit = None
                        self.last_goal = "scout_low_step"
                        return (test,)
        if dy > 4.67 and p.kind == 2:
            diagonal = switchback(s, t, o, g, known)
            if diagonal:
                self.clear(t, False)
                self.last_goal = "alternating_steps"
                return (diagonal,)
        if dy > 4.7 and abs(dx) > 4.4:
            # A visible spring needs headroom above its launch point. Give
            # it priority over a reverse climb into an already seen cul-de-sac.
            pads = [
                e
                for e in g.traces
                if e.src == p
                and e.mode == "pad"
                and (e.target - x) * sign(dx) > -0.25
                and abs(e.target - o["x"]) < abs(dx) + 0.32
                and g.headroom(e.target, e.dst.y) > min(6.4, dy + 0.22)
                and g.ban.get(e.key(), 0) <= t
                and g.edge_errors[e.key()] < 2
                and e.risk <= 1.66
            ]
            if pads:
                self.clear(t, False)
                self.last_goal = "launch"
                return (min(pads, key=lambda e: e.cost + e.risk * 15 + abs(e.target - o["x"]) * 3),)
        # An observed access shelf with a high free column beats a new
        # probe underneath a projected exit. This also preserves the
        # approach direction as the relative goal changes sides.
        survey_exit = (o.get("kind") == "gate" or o.get("gate")) and not s["enemyCount"]
        if (
            survey_exit
            and dy > 4.69
            and p.kind == 1
            and p.inside(o["x"], 0.35)
            and g.headroom(o["x"], p.y) < dy + 0.36
        ):
            via = [
                e
                for e in g.traces
                if e.src == p
                and e.mode == "rise"
                and e.dst.kind == 2
                and 1.5 < e.dst.y - p.y < 4.66
                and e.dst.y < o["y"] + 0.43
                and e.dst.dx(x) < 15
                and g.headroom(e.target, e.dst.y) > min(4.05, o["y"] - e.dst.y + 0.85)
                and g.ban.get(e.key(), 0) <= t
                and g.edge_errors[e.key()] < 2
                and e.risk < 1.9
            ]
            if via:
                self.clear(t, False)
                self.last_goal = "ceiling_exit"
                return (
                    min(
                        via,
                        key=lambda e: (
                            e.cost + 12 * e.risk + 6 * e.dst.dx(o["x"]) - 22 * (e.dst.y - y)
                        ),
                    ),
                )
        if self.commit:
            cur = self.commit
            if (
                t - cur["t"] > min(345, 115 + 17 * cur["span"])
                or abs(y - cur["y"]) > 0.42
                or t - cur["last"] > 79
            ):
                self.clear(t, abs(y - cur["y"]) < 0.42)
            elif (cur["way"] * dx < -3.65 and cur["reason"] != "far_lip") or (
                cur["reason"] == "under" and dy < 1
            ):
                self.clear(t, False)
            else:
                gap = (cur["aim"] - x) * cur["way"]
                if gap < 0.29 or s["rays"][side(cur["way"])] < 0.65:
                    self.clear(t, False)
                else:
                    if gap < cur["best"] - 0.28:
                        cur.update(best=gap, last=t)
                    return self.step(s, t, g)
        hidden = (o.get("kind") == "gate" or o.get("gate")) and not s["enemyCount"]
        elapsed = t - max(self.latest, self.begin if self.begin is not None else t)
        # When a destination is several storeys higher, a path along the
        # lower floor can take us away from a verified upper connection.
        if dy > 5.1 and (hidden or elapsed > 144):
            candidates = []
            for m, (cost, lx, path) in known.items():
                if (
                    not path
                    or len(path) > 3
                    or m.kind != 2
                    or m.y - y < 1.62
                    or m.y > o["y"] + 0.65
                ):
                    continue
                e = path[0]
                if (
                    e.mode not in ("rise", "pad")
                    or g.ban.get(e.key(), 0) > t
                    or e.risk > 1.66
                    or g.edge_errors[e.key()] > 1
                ):
                    continue
                if m.dx(x) > min(5.2, abs(dx) + 1.6):
                    continue
                if not hidden and m.dx(o["x"]) > abs(dx) + 0.72:
                    continue
                if (
                    (not hidden or abs(dx) > 7 and not g.blocked(x, y, sign(dx)))
                    and (m.center() - x) * dx < 0
                    and m.dx(x) > 0.75
                ):
                    continue
                price = cost * 0.08 - 3.8 * (m.y - y) + m.dx(o["x"]) * 0.52 + min(4.0, m.dx(x))
                candidates.append((price, e))
            if candidates:
                option = min(candidates, key=lambda z: z[0])[1]
                self.last_goal = "tread"
                return (option,)
        if elapsed < 145:
            return
        data = []
        # Carve out corridors that are actually free near the floor.
        for k in (1, -1):
            run = (p.edge(k) - x) * k
            room = s["rays"][side(k)] - 0.34
            if room < 1.6 or run < 1.62:
                continue
            forward = dx * k
            if (
                not hidden
                and dy > 4.76
                and p.kind == 1
                and forward > 4.0
                and p.inside(o["x"], 2.42)
            ):
                # Explore beneath the remote target; stopping right at its
                # horizontal projection cannot reveal its access shaft.
                span = min(run - 0.52, room - 0.31, max(forward + 2.3, 5.0))
                reason = "under"
                utility = 4.2
            elif (
                dy < -5.22
                and p.kind == 1
                and forward > 6.40
                and run < forward + 3.14
                and p.span() > 7.35
            ):
                if any(
                    e.dst.kind == 2 and e.dst.y < p.y - 0.45 and 0 < (e.target - x) * k < 3
                    for e in g.traces
                ):
                    continue
                span = min(room - 0.15, run + 0.85)
                reason = "far_lip"
                utility = 3.2
            else:
                continue
            if span < 1.1:
                continue
            probe = x + k * span
            tag = (round(y * 2), k, round(probe / 3))
            if self.denied.get(tag, 0) > t:
                continue
            if any(q.kind == 4 and q.dx(probe) < 1.0 and abs(q.y - y) < 0.7 for q in g.nodes):
                continue
            recent = sum(
                t - self.coverage.get((round((x + k * span * u) / 1.2), round(y * 1.5)), -99999)
                < 440
                for u in (0.3, 0.7, 1)
            )
            risk = max(g.price(x + k * span * u, y, t) for u in (0.25, 0.6, 1))
            if risk > 3 or (recent >= 3 and forward < run * 0.75):
                continue
            data.append(
                (
                    utility + span * 0.32 - risk - recent * 0.39,
                    dict(
                        t=t,
                        last=t,
                        y=y,
                        aim=probe,
                        span=span,
                        best=span,
                        way=k,
                        reason=reason,
                        tag=tag,
                    ),
                )
            )
        if data:
            self.commit = max(data, key=lambda z: z[0])[1]
            return self.step(s, t, g)

    def step(self, s, t, g):
        p = g.current
        c = self.commit
        x = s["footX"]
        k = c["way"]
        aim = c["aim"]
        if not p.inside(aim) and c["reason"] == "far_lip":
            g0 = s["rays"][side(k)]
            if g0 > abs(p.edge(k) - x) + 0.65:
                aim = p.edge(k) + k * 0.65
            else:
                aim = p.secure(aim, 0.31)
        else:
            aim = p.secure(aim, 0.42)
        self.last_goal = c["reason"]
        return (Link(p, p, "walk", x, aim, 12 * abs(aim - x), g.price(aim, p.y, t), 0.25),)
