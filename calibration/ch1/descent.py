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
