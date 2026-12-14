"""Identify a solid partition with an observed low passage.
Require a connected underside, both side walls, accessible floor and an exit
landing. A pair of isolated side rays is not sufficient. Caller still arbitrates
urgent defense. All decisions use the measured graph of this visit.
"""

from terrain import spans, sign, axis, side, entities


def partitions(g):
    for roof, points in g.roof.items():
        if len(points) < 5:
            continue
        for a, b in spans(points, 3):
            if not 6 <= b - a <= 74:
                continue

            def height(w):
                return max(
                    (
                        hi
                        for lo, hi in spans(g.wall.get(w, ()), 4)
                        if lo <= roof + 4 and hi >= roof + 8
                    ),
                    default=roof,
                )

            h = min(height(a), height(b))
            if h >= roof + 13:
                yield (a * 0.1, b * 0.1, roof * 0.1, h * 0.1)


def intersects(g, n, m):
    # Only for proposed lateral leaps. A ledge on top is reachable even
    # when an observed column prevents crossing *through* the solid.
    if n.right < m.left:
        lo, hi = n.right, m.left
    elif m.right < n.left:
        lo, hi = m.right, n.left
    else:
        return False
    if hi - lo < 0.5:
        return False
    for wall, ys in g.wall.items():
        if not lo - 0.17 <= wall * 0.1 <= hi + 0.17:
            continue
        bot = min(n.y, m.y) + 0.45
        top = max(n.y, m.y) + 0.55
        if any(u * 0.1 <= bot and v * 0.1 >= top + 1.10 and v - u >= 18 for u, v in spans(ys, 4)):
            return True
    return False


class Passage:
    def __init__(self):
        self.run = None
        self.failed = {}
        self.last_hit = None
        self.last_drop = -99
        self.last_attempt = -99
        self.completed = 0

    def start(self, s, t, o, g):
        x, y = s["footX"], s["footY"]
        k = sign(o["dx"])
        if abs(o["dx"]) < 1.5 or not g.current:
            return
        feasible = []
        for a, b, ceil, top in partitions(g):
            first, end = (a, b) if k > 0 else (b, a)
            if (x - first) * k > 0.38 or (o["x"] - end) * k < 0.05:
                continue
            if o["y"] < ceil - 0.35 or top < min(y, o["y"]) + 0.30:
                continue
            if abs(first - x) > 14.0 or abs(o["x"] - end) > 10.5 or o["y"] - ceil > 5.1:
                continue
            tag = (round(a * 10), round(b * 10), round(ceil * 10), k)
            if self.failed.get(tag, 0) > t:
                continue
            for floor in g.nodes:
                if (
                    floor.kind != 1
                    or not floor.inside(first - k * 0.32, 0.24)
                    or not floor.inside(end, 0.32)
                ):
                    continue
                if not 1.45 < ceil - floor.y < 6.9:
                    continue
                if y < floor.y - 0.5 or y > floor.y + 10.96:
                    continue
                if g.current.kind == 1 and abs(y - floor.y) > 0.35:
                    continue
                lip = end + 0.92 * k
                land = max(
                    (
                        m
                        for m in g.nodes
                        if m.kind == 1
                        and m.inside(lip, 0.1)
                        and floor.y - 4.7 < m.y < floor.y + 0.31
                    ),
                    key=lambda m: m.y,
                    default=None,
                )
                if not land:
                    continue
                if g.price(lip, land.y, t) > 2.55 or g.price((a + b) * 0.5, floor.y, t) > 2.55:
                    continue
                if not floor.inside(x, 0.28):
                    continue
                if g.blocked(first - 0.42 * k, floor.y, k):
                    continue
                if any(
                    z.kind == 1 and z.inside(x, -0.15) and floor.y + 0.4 < z.y < y - 0.1
                    for z in g.nodes
                ):
                    continue
                feasible.append(
                    (
                        abs(end - x) + abs(y - floor.y),
                        dict(
                            tag=tag,
                            way=k,
                            roof=ceil,
                            deck=floor.y,
                            lip=lip,
                            outer=first,
                            at=t,
                            progress=t,
                            min_cost=999,
                        ),
                    )
                )
        if feasible:
            self.run = min(feasible, key=lambda v: v[0])[1]

    def cancel(self, t, failed=False):
        if self.run and failed:
            self.failed[self.run["tag"]] = t + 525
        self.run = None

    def choose(self, s, t, d, o, agent):
        g = agent.g
        x, y = s["footX"], s["footY"]
        if (
            not o
            or d["task"] not in ("explore", "fight", "exit", "reward")
            or o.get("popup")
            or s["blocked"]
        ):
            self.cancel(t)
            return
        if any(
            q["hp"] >= 1
            and abs(q["dx"]) < 2.8
            and abs(q["dy"]) < 1.5
            and s["rays"][side(sign(q["dx"]))] > abs(q["dx"]) - 0.34
            for q in entities(s)
        ):
            self.cancel(t)
            return
        if not self.run and s["grounded"]:
            edge = (d.get("path") or {}).get("edge") or {}
            if (
                edge.get("mode") == "rise"
                and edge["landing"][3] == 2
                and edge["landing"][2] > y + 0.65
                and edge["risk"] < 1.9
                and g.headroom(edge["at"], y) > edge["landing"][2] - y + 0.88
            ):
                return
        if not self.run and s["grounded"] and t - max(agent.started or 0, agent.f.last_damage) > 86:
            self.start(s, t, o, g)
        r = self.run
        if not r:
            return
        x, y = s["footX"], s["footY"]
        k = r["way"]
        left = (r["lip"] - x) * k
        cost = left + max(0, y - r["deck"])
        if left <= 0.12:
            # Traversal has been sampled. Allow an ascent on either side before returning.
            self.failed[r["tag"]] = t + 740
            self.completed += 1
            self.cancel(t)
            return
        if (o["x"] - r["outer"]) * k < -0.25 or o["y"] < r["deck"] - 5:
            self.cancel(t)
            return
        if cost < r["min_cost"] - 0.27:
            r.update(min_cost=cost, progress=t)
        if t - r["progress"] > 113 or t - r["at"] > 384:
            self.cancel(t, True)
            return
        d["passage"] = dict(r)
        if not s["grounded"]:
            if s["vy"] > 2.5 and y > r["roof"]:
                return 0, "survey_column"
            return (
                axis(k) if y < r["roof"] - 1.0 or abs(x - r["outer"]) > 1.22 else 0
            ), "steer_under"
        p = g.current
        if p and p.kind == 2 and y > r["deck"] + 0.4:
            if t - self.last_drop >= 14:
                self.last_drop = t
                return 96, "descend_bypass"
            return 0, "release_bypass"
        if abs(y - r["deck"]) < 0.42 and s["rays"][side(k)] > 0.54:
            return axis(k), "underpass"
        if y < r["deck"] - 0.3:
            self.cancel(t)
            return
        self.cancel(t, True)
