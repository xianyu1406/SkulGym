"""Probe a reachable lateral frontier after repeated high-goal failures.
The same reachable set is consulted after each change of surface.
"""

from terrain import Link, Deck, sign, axis, side


class Horizon:
    def __init__(self):
        self.target = None
        self.blacklist = {}
        self.started = None
        self.candidates = []

    def continue_rise(self, s, t, g, known, goal, survey):
        """Keep a reachable takeoff in preference to another exploratory walk.
        Recheck the measured edge and new threats on every decision.
        """
        if not self.target or not s["grounded"] or s["blocked"] or not g.current:
            return
        tag, point, dst, born = self.target
        p = g.current
        if (
            t - born > 345
            or born <= survey.latest
            or p.kind != 1
            or goal["dy"] < 4.45
            or not 1.46 < dst.y - p.y < 4.54
            or dst.kind != 2
        ):
            return
        from terrain import entities

        if any(q["hp"] > 0 and abs(q["dx"]) < 3.5 and abs(q["dy"]) < 1.45 for q in entities(s)):
            return
        if t - max(survey.latest, survey.begin or 0) < 230:
            return
        steps = [
            e
            for e in g.traces
            if e.src == p
            and e.mode == "rise"
            and e.dst.kind == dst.kind
            and abs(e.dst.y - dst.y) < 0.25
            and e.dst.inside(point, 0.28)
        ]
        if not steps:
            return
        e = min(steps, key=lambda q: abs(q.target - point))
        if (
            g.ban.get(e.key(), 0) > t
            or g.edge_errors[e.key()] >= 2
            or e.risk > 1.85
            or not p.inside(e.depart, 0.18)
            or g.price(e.depart, e.src.y, t) > 2
        ):
            return
        x = s["footX"]
        if (
            s["rays"][side(sign(e.depart - x))] < abs(e.depart - x) - 0.6
            and abs(e.depart - x) < 15.7
        ):
            return
        survey.clear(t, False)
        return self.via(s, t, g, (e,), None)

    def alternatives(self, s, t, g, known, goal):
        x, y = s["footX"], s["footY"]
        limits = g.walklo, g.walkhi
        choices = []
        if None in limits:
            return choices
        for p, (cost, arrive, path) in known.items():
            if p.kind not in (1, 2) or not path or len(path) > 5:
                continue
            if any(q.risk > 2.5 or g.ban.get(q.key(), 0) > t for q in path):
                continue
            if any(
                q.mode == "bridge"
                and q.src == g.current
                and abs(q.target - x) > s["rays"][side(sign(q.target - x))] + 1.6
                for q in path
            ):
                continue
            if any(q.mode == "bounce" and q.dst.y > y + 4 and p.y < q.dst.y - 0.8 for q in path):
                continue
            for side0 in (1, -1):
                high = limits[1] if side0 > 0 else limits[0]
                point = p.secure(p.edge(side0), 0.55)
                extension = side0 * (point - high)
                if extension < 1.54 or (point - x) * side0 < 1.6:
                    continue
                if p.y < y - 4.1 and t - self.started < 510:
                    continue
                tag = (side0, round(p.y), round(point))
                if self.blacklist.get(tag, 0) > t:
                    continue
                if any(
                    q.kind == 4 and p.y - 0.08 < q.y < p.y + 0.75 and q.inside(point, 0.8)
                    for q in g.nodes
                ):
                    continue
                depth = max(0, y - p.y)
                v = (
                    extension * 7.5
                    + (p.y - y) * 4
                    + 2.1 * (side0 * (goal["x"] - x) > 0)
                    - cost * 0.12
                    - len(path) * 1.2
                    - depth * 5
                )
                if path[0].mode == "rise" and len(path) == 1:
                    v += 15.0
                if v < -12:
                    continue
                choices.append((v, tag, point, p, path))
        return choices

    def sample(self, s, t, g, o, known, agent):
        if not s["grounded"] or not g.current or s["blocked"]:
            return
        quiet = t - agent.f.last_damage
        if o["dy"] < -4.2 and quiet > 180 and t - (agent.started or 0) > 214:
            self.target = None
            return self.down(s, t, g, o, known)
        if o["dy"] < 3.6 or quiet < 224 or t - (agent.started or 0) < 254:
            self.target = None
            self.started = t
            return
        if self.started is None:
            self.started = t
        x, y = s["footX"], s["footY"]
        if self.target:
            tag, point, p, born = self.target
            if t - born > 395 or abs(p.y - y) < 0.4 and p.inside(x, 0.22):
                self.blacklist[tag] = t + 360
                self.target = None
            else:
                p2 = next(
                    (u for u in known if abs(u.y - p.y) < 0.35 and u.inside(point, 0.22)), None
                )
                if p2 and known[p2][-1]:
                    return self.via(s, t, g, known[p2][-1], agent)
                self.target = None
        # Horizontal novelty was repeatedly interrupting approaches toward
        # verified take-off positions on the other side of a long platform.
        # Preserve a safe rise to an unvisited, measured surface.
        climbs = []
        lateral = self.alternatives(s, t, g, known, o)
        for e in g.traces:
            if e.mode != "rise" or e.dst.kind not in (1, 2) or e.dst.y < y + 1.12 or e.risk > 2.24:
                continue
            if g.ban.get(e.key(), 0) > t or g.edge_errors[e.key()] >= 2:
                continue
            if any(
                abs(py - e.dst.y) < 0.35 and e.dst.inside(px, 0.5) and t - when < 460
                for _, (px, py), _, when in g.crossings[-10:]
            ):
                continue
            if (
                lateral
                and g.walklo is not None
                and g.walklo + 0.4 < e.target < g.walkhi - 0.4
                and any(
                    abs(b - e.dst.y) < 0.44 and e.dst.inside(z, 0.5)
                    for _, (z, b), _, _ in g.crossings
                )
            ):
                continue
            if e.dst.y - y > 4.63 or abs(e.target - x) > 13.4:
                continue
            if e.dst.kind == 1 and g.headroom(e.depart, y) < min(2.42, e.dst.y - y + 0.55):
                continue
            value = (
                6 * (e.dst.y - y)
                + min(e.dst.span(), 3)
                - 0.45 * abs(e.target - x)
                - abs(e.target - o["x"]) * 0.26
            )
            tag = (sign(e.target - x), round(e.dst.y), round(e.target))
            if self.blacklist.get(tag, 0) <= t:
                climbs.append((value, tag, e))
        if climbs:
            value, tag, e = max(climbs, key=lambda k: k[0])
            self.target = tag, e.target, e.dst, t
            self.candidates = [(round(v, 1), k, round(e.target, 1)) for v, k, e in climbs]
            return self.via(s, t, g, (e,), agent)
        choices = lateral
        if not choices:
            return
        value, tag, point, p, path = max(choices, key=lambda z: z[0])
        self.target = tag, point, p, t
        self.candidates = [(round(v, 1), a, round(u, 1)) for v, a, u, _, _ in choices]
        return self.via(s, t, g, path, agent)

    def via(self, s, t, g, path, agent):
        e = path[0]
        x, y = s["footX"], s["footY"]
        k = sign(e.depart - x)
        pad = next(
            (
                p
                for p in g.nodes
                if p.kind == 4
                and 0.18 < p.y - y < 0.9
                and 0.12 < (p.center() - x) * k < (e.depart - x) * k - 0.45
            ),
            None,
        )
        if pad and e.mode in ("rise", "bridge", "walk", "fall") and abs(pad.center() - x) < 2.52:
            aim = pad.edge(k) + k * 1.22
            if g.current.inside(aim, -0.12) and s["rays"][4] > 3.67:
                return (Link(g.current, g.current, "bridge", x, aim, 57, 0, 0.2),)
        return path

    def down(self, s, t, g, o, known):
        # A confirmed thin landing above a hidden lower area is preferable
        # to reversing again on a long solid ledge toward the vertical projection.
        n = g.current
        if n.kind != 1 or n.span() < 2.36:
            return
        entries = []
        for e in g.traces:
            if e.dst.kind != 2 or e.mode not in ("bridge", "fall"):
                continue
            if e.dst.y >= n.y - 0.8 or e.risk >= 2.6 or g.ban.get(e.key(), 0) > t:
                continue
            if e.dst.y < o["y"] - 1.65 or e.dst.span() < 0.47:
                continue
            if e.dst.y < o["y"] + 0.55 and e.dst.dx(o["x"]) > 2:
                continue
            if any(
                abs(py - e.dst.y) < 0.38 and e.dst.inside(px, 0.4) and t - when < 280
                for _, (px, py), _, when in g.crossings[-8:]
            ):
                continue
            val = (
                abs(e.depart - s["footX"]) * 0.34
                + abs(o["y"] - e.dst.y)
                + 0.34 * e.dst.dx(o["x"])
                - min(3, e.dst.span())
            )
            entries.append((val, e))
        if entries:
            e = min(entries, key=lambda a: a[0])[1]
            k = sign(e.dst.center() - n.center())
            if e.dst.dx(n.edge(k)) < 1.28 and n.y - e.dst.y <= 2.18 and e.dst.span() < 1.8:
                e = e._replace(mode="fall", depart=n.edge(k) + k * 0.46, target=e.dst.center())
            return (e,)
