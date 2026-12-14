"""Preserve the useful part of an already solved route when changing exits.
No interaction, clearance, combat, or scoring predicates are changed here.
"""

from terrain import axis, side, sign


class SameDeck:
    def route(self, s, t, d, agent):
        if d.get("task") != "exit" or not s["grounded"] or s["blocked"] or not s["cleared"]:
            return
        if d.get("base") == 98 or d.get("nav") in ("interact", "separate_prompts"):
            return
        o = d.get("object")
        if (
            not o
            or not o.get("active")
            or not o.get("interactive")
            or not o.get("gate")
            or o.get("popup")
        ):
            return
        n = agent.g.current
        if not n or n.kind != 1 or abs(o["dy"]) > 0.33:
            return
        x = s["footX"]
        if not n.inside(o["x"], -0.18) or not n.inside(x, 0.02) or n.span() < 2.2:
            return
        if s["rays"][side(sign(o["dx"]))] < abs(o["dx"]) - 0.25:
            return
        if any(
            p.kind == 4 and min(x, o["x"]) < p.center() < max(x, o["x"]) and abs(p.y - n.y) < 0.96
            for p in agent.g.nodes
        ):
            return
        k = axis(o["dx"], 0.16)
        old = d["base"]
        if 6 <= old <= 8:
            if abs(o["dx"]) > 3.8 and o["dx"] * s["facing"] > 0:
                return
        elif old == k or (old in (1, 2) and old == axis(o["dx"], 0)):
            return
        # Intervene only against a real attempted detour or reversal.
        if (
            d["nav"] in ("step", "recover_approach", "recover_landing_dash", "wait")
            and abs(o["dx"]) < 0.70
        ):
            return
        if k or abs(o["dx"]) <= 0.16:
            return k, "same_deck_exit"
