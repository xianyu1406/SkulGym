"""Post-discovery feasibility check. No model changes and no main-test retakes."""

from pilot54 import Board, entities, CONFIG
from navigation54 import LocalGraph


class ExitGraph(LocalGraph):
    def __init__(self):
        super().__init__()
        self.descend_cooldown = 0
        self.under = 0

    def navigate(self, s, t, goal, path, explore=False):
        if goal.get("kind") != "gate":
            return super().navigate(s, t, goal, path, explore)
        # An upper surface can end at a tall wall; when the gate is lower,
        # test a platform drop before a speculative second jump.
        dx = goal["x"] - s["footX"]
        dy = goal["y"] - s["footY"]
        r = s["rays"][0 if dx > 0 else 8]
        direction = 2 if dx > 0 else 1
        if s["grounded"] and dy < -1.2 and t >= self.descend_cooldown:
            self.descend_cooldown = t + 36
            self.under = t + 16
            return 96, "gate_drop"
        if dy < -0.5 and t < self.under:
            return direction, "underpass"
        if dy < -0.5 and r > 1:
            return direction, "toward_lower"
        if s["grounded"] and dy > 4.78:
            # A previous touchdown at an intermediate height is stronger
            # evidence of a viable step than a diagonal ray off a wall.
            stairs = [
                v
                for v in self.stands.values()
                if 1.2 < v[1] - s["footY"] < 4.65 and (v[0] - s["footX"]) * dx > 0
            ]
            if stairs:
                intermediate = min(
                    stairs, key=lambda q: abs(q[0] - s["footX"]) + abs(q[0] - goal["x"]) * 0.4
                )
                route = path | dict(points=[intermediate])
                return super().navigate(s, t, goal, route, explore)
        return super().navigate(s, t, goal, path, explore)


class Alternate(Board):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.scope == "E":
            self.route = ExitGraph()

    def act(self, s, t):
        if self.arm != "budget":
            return super().act(s, t)
        import copy

        preview = copy.deepcopy(self.route)
        preview.sample(s, t)
        present = entities(s)
        goals = [q for q in present if q["uid"] in self.goals and q["hp"] > 0]
        hp = sum(q["hp"] for q in goals)
        rate = CONFIG["scales"]["interval"] / CONFIG["scales"]["base_hit"]
        needed = hp * rate * 0.82
        offers = []
        for o in present:
            if o["uid"] not in self.goals and o["kind"] == "ForestKeeper":
                p = preview.plan(o)
                travel = max(p["cost"], max(0, abs(o["dx"]) - 1.7) * 12)
                cost = travel * 1.6 + o["hp"] * rate + needed
                offers.append((o["uid"], cost))
        # V5.4 admits just the two high casters as optional goals for this
        # task. If even the cheaper detour is impossible, keep all mandatory IDs.
        blocked = bool(offers) and min(c for u, c in offers) > 720 - t
        original = self.scope
        self.scope = "required" if blocked else "B"
        try:
            d = super().act(s, t)
        finally:
            self.scope = original
        return d | dict(off_task_estimate=offers, objective_only=blocked)
