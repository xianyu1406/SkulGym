"""Reconcile reachability, attack priority and vertical travel.
A tall face with a continuous underside is evidence of a detour. No
unobserved landing is inserted in the terrain graph. An indicated enemy is
still a real actor; intermediate waypoints belong to navigation only.
"""

from typing import NamedTuple
from terrain import spans


class Face(NamedTuple):
    x: float
    bottom: float
    top: float
    interior: int

    def encloses(self, q):
        return (q["x"] - self.x) * self.interior > 0.38 and self.bottom + 0.35 < q[
            "y"
        ] < self.top - 2.38

    def by_opening(self, x):
        return -6.2 < (x - self.x) * self.interior < -0.55


def faces(g):
    # Require a surface normal change, not a guessed border of the screen.
    for col, levels in g.wall.items():
        if len(levels) < 8 or max(levels) - min(levels) < 50:
            continue
        for lo, hi in spans(levels, 7):
            if hi - lo < 50:
                continue
            for h, bins in g.roof.items():
                if abs(h - lo) > 5 or len(bins) < 7:
                    continue
                for left, right in spans(bins, 6):
                    if right - left < 35:
                        continue
                    if abs(right - col) <= 4:
                        yield Face(col / 10, h / 10, hi / 10, -1)
                    elif abs(left - col) <= 4:
                        yield Face(col / 10, h / 10, hi / 10, 1)


def alternate_level(agent, s, t, pool, rating):
    pick, rows = rating
    q = pool[pick]
    if len(pool) < 2 or abs(q["dy"]) < 3.35:
        return rating
    live = [i for i, p in enumerate(pool) if p["hp"] >= 1 and p["maxhp"] >= 1 and not p["immune"]]
    if any(abs(pool[i]["dy"]) < 1.45 and abs(pool[i]["dx"]) < 3.6 for i in live):
        return rating
    g = agent.g
    y = s["footY"]
    for face in faces(g):
        if not face.encloses(q):
            continue
        below = y < face.bottom - 0.52
        if below:
            if any(pool[i]["y"] < face.bottom and abs(pool[i]["dy"]) < 3.35 for i in live):
                continue
            lift = agent.spring.route
            if not (
                (lift and face.by_opening(lift["low"].center()))
                or any(
                    link["confirmed"]
                    and face.by_opening(link["low"].center())
                    and abs(link["low"].y - y) < 4.45
                    and link["high"].y < face.top + 0.35
                    for link in agent.spring.lifts(g, t)
                )
            ):
                continue
        elif y < face.top - 1.49:
            continue
        # Prefer an opponent reachable from the accessible upper terrace
        # before attempting the deep descent. Existing scores break ties.
        above = [
            i
            for i in live
            if face.top - 1.43 <= pool[i]["y"] <= face.top + 3.7
            and (pool[i]["x"] - face.x) * face.interior >= -0.30
            and (below or abs(pool[i]["dy"]) < 4.65)
            and agent.defer.get(pool[i]["uid"], -1) <= t
        ]
        if not above:
            continue
        new = max(above, key=lambda i: rows[i]["value"])
        rows[new]["access"] = dict(
            blocked=face, earlier=q["uid"], reason="relay" if below else "same_level"
        )
        return new, rows
    return rating


def via_opening(agent, s, t, goal):
    # If there is no actor on the upper level, we may still need to go over
    # its rim. Commit only to the observed outside column and lip.
    g = agent.g
    for face in faces(g):
        if not face.encloses(goal) or s["footY"] > face.top + 1.0:
            continue
        route = agent.spring.route
        if route and route.get("side_launch"):
            continue
        if route:
            options = (route,)
        elif s["footY"] < face.bottom - 0.45 and s["grounded"]:
            options = agent.spring.lifts(g, t)
        else:
            continue
        for step in options:
            if not step["confirmed"] or not face.by_opening(step["low"].center()):
                continue
            if step["low"].y > face.bottom or not face.bottom + 0.5 < step["high"].y < face.top:
                continue
            xx = face.x + face.interior * 1.58
            yy = face.top + 0.12
            return dict(x=xx, y=yy, dx=xx - s["footX"], dy=yy - s["footY"], barrier=face)
    return None


def sealed_direction(g, n, k, target_x, target_y):
    # Do not send a descent toward the outside of the very wall which
    # blocks returning to the target's floor. Symmetric in both directions.
    for face in faces(g):
        if face.interior != -k:
            continue
        if not -0.42 <= (face.x - n.edge(k)) * k <= 3.45 or abs(face.top - n.y) > 1.85:
            continue
        if face.encloses(dict(x=target_x, y=target_y)):
            return True
    return False
