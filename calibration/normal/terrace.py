"""Survey the high end of a shelf before dropping back to a lower launcher."""

from terrain import axis, side, sign


class Terrace:
    def __init__(self):
        self.probe = None
        self.sampled = []

    def advance(self, s, t, d, o, g):
        p = g.current
        if (
            not p
            or not s["grounded"]
            or s["enemyCount"]
            or d["task"] != "explore"
            or not o
            or o.get("kind") != "gate"
            or o["dy"] < 2.4
        ):
            self.probe = None
            return
        x, y = s["footX"], s["footY"]
        if self.probe:
            goal, height, opened = self.probe
            if (
                abs(y - height) > 0.45
                or abs(x - goal) < 0.33
                or t - opened >= 117
                or s["rays"][side(sign(goal - x))] < 0.55
            ):
                self.probe = None
                return
            if any(
                a.mode == "pad"
                and a.target > p.left - 0.2
                and a.target < p.right + 0.2
                and abs(a.target - x) < 4.0
                for a in g.traces
            ):
                self.probe = None
                return
            return axis(goal - x), "survey_shelf"
        if p.span() < 3.7 or p.kind != 1:
            return
        path = (d.get("path") or {}).get("path") or []
        drop = bool(
            path and path[0]["mode"] in ("fall", "drop") and path[0]["landing"][2] < y - 1.0
        )
        if not drop:
            return
        k = -sign(path[0]["takeoff"] - p.center())
        if any(
            abs(y - h) < 0.37 and abs(x - q) < p.span() * 0.82 and t - tm < 900
            for q, h, tm in self.sampled
        ):
            return
        distance = min(6.3, (p.edge(k) - x) * k - 0.64, s["rays"][side(k)] - 0.53)
        if distance < 2.05:
            return
        extent = x + distance * k
        if g.price(extent, y, t) > 3:
            return
        self.probe = (extent, y, t)
        self.sampled.append((x, y, t))
        return axis(k), "survey_shelf"
