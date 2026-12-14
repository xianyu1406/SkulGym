"""Spend a charge on real, time-local danger before using it as locomotion.
All offsets are actor-relative. No corridor or encounter identifier is available here.
"""

from terrain import axis, sign, side, entities


class Reserve:
    def __init__(self):
        self.protect = -1

    def action(self, s, t, plan, agent, vote):
        if plan["task"] != "fight":
            return vote
        key, reason, eta, impact = vote
        if s["motionClip"] == "Dash" and t < self.protect:
            return 0, "finish_guard", eta, True
        if (
            reason in ("animation_guard", "evade", "reverse_guard", "partial_dash")
            and 6 <= key <= 8
        ):
            self.protect = t + 11
            return vote
        if reason in (
            "complete_evasion",
            "hold",
            "short_guard",
            "vertical_guard",
            "cancel_on_ledge",
        ):
            return vote
        nearest = min(
            (a for a in entities(s) if a["hp"] > 0 and abs(a["dy"]) < 2.4),
            key=lambda a: abs(a["dx"]) + abs(a["dy"]),
            default=None,
        )
        if not s["grounded"]:
            # A landing correction took priority over an actual projectile warning.
            # Use the charge in the air; prefer the already selected landing side.
            anticipated = 0 < eta <= 8 or reason == "keep_landing" and impact
            if (
                anticipated
                and s["dashReady"]
                and s["motionClip"] not in ("Dash", "Skill")
                and t - agent.motion.flight.last >= 13
            ):
                goal = agent.motion.leg
                x = s["footX"]
                wanted = goal.target if goal else x + s["facing"] * 1.4
                y = s["footY"]
                choices = []
                for k in (-1, 1):
                    dx = min(2.55, max(0, s["rays"][side(k)] - 0.32))
                    q = x + dx * k
                    if dx < 0.36:
                        continue
                    decks = [
                        p
                        for p in agent.g.nodes
                        if p.kind in (1, 2) and -5.5 < p.y - y < 0.5 and p.inside(q, 0.3)
                    ]
                    if not decks and (not goal or not goal.dst.inside(q, 0.22)):
                        continue
                    surface = max(decks, key=lambda p: p.y) if decks else goal.dst
                    risk = agent.g.price(q, surface.y, t)
                    if risk > 3.5:
                        continue
                    choices.append((abs(q - wanted) + risk * 2 + 0.4 * (k != s["facing"]), k))
                if choices:
                    k = min(choices)[1]
                    self.protect = t + 11
                    return (7 if k < 0 else 8), "air_cover", eta, True
            return vote
        if impact or s["motionClip"] == "Dash":
            return vote
        if 6 <= key <= 8 and plan.get("nav") in (
            "melee",
            "advance",
            "close_dash",
            "recover_approach",
        ):
            if nearest and abs(nearest["dx"]) < 7.0:
                ox = nearest["dx"]
                if abs(ox) < 1.55 and ox * s["facing"] > -0.18:
                    return 9 + axis(ox, 0.46), "ground_counter", eta, False
                return axis(ox), "keep_charge", eta, False
        if 12 <= key <= 14 and nearest:
            # Throw has a 24-tick non-dashable commitment. Keep it for
            # free hits on approach; only take a close cast during a stagger.
            o = nearest
            if (
                abs(o["dx"]) < 2.30
                and not o["stun"]
                or any(
                    "Attack" in v["clip"] or "Tackle" in v["clip"]
                    for v in entities(s)
                    if abs(v["dx"]) < 5.5 and abs(v["dy"]) < 2.5
                )
            ):
                dx = o["dx"]
                return (
                    (
                        9 + axis(dx, 0.47)
                        if abs(dx) < 1.58 and dx * s["facing"] > -0.2
                        else axis(dx)
                    ),
                    "avoid_lock",
                    eta,
                    False,
                )
        return vote


class Ledge:
    """Leave recurrent detours from the landing edge of a higher shelf."""

    def __init__(self):
        self.p = None
        self.cool = {}

    def nudge(self, s, t, d, goal, agent):
        x, y = s["footX"], s["footY"]
        dx, dy = goal["dx"], goal["dy"]
        g = agent.g
        if self.p:
            a = self.p
            if (
                t - a["at"] > 95
                or goal.get("uid") != a["uid"]
                or y < a["y"] - 0.41
                or (s["grounded"] and t - a["at"] > 8)
                or abs(dy) < 0.76
            ):
                self.p = None
                return
            k = a["way"]
            if s["grounded"] and t - a["at"] < 8 and not s["motionClip"]:
                return 3 + axis(k), "retry_takeoff"
            if (
                s["vy"] < 3.8
                and s["airJumpCount"] == 0
                and s["rays"][4] > 1.68
                and dy > 0.46
                and t - a["at"] >= 11
            ):
                return 3 + axis(dx), "lift_to_target"
            return axis(dx, 0.25), "aim_at_shelf"
        if not (
            s["grounded"]
            and g.current
            and t - agent.f.last_damage > 210
            and 1.42 < dy < 4.46
            and 1.22 < abs(dx) < 6.1
            and abs(goal.get("vy", 0)) < 0.6
            and d.get("nav")
            in (
                "walk_through",
                "to_edge",
                "explore",
                "step",
                "drop",
                "search_fast",
                "recover_approach",
                "advance",
            )
            and agent.motion.can_jump(s, t)
        ):
            return
        k = sign(dx)
        p = g.current
        edge = p.edge(k)
        tag = (round(edge), round(y), k)
        if (
            self.cool.get(tag, 0) > t
            or p.inside(goal["x"], 0.63)
            or abs(edge - x) > 2.31
            or s["rays"][side(k)] < 1.44
        ):
            return
        if abs(edge - x) > 0.78:
            return axis(dx), "launch_at_lip"
        if s["rays"][4] < 2.25:
            return
        self.p = dict(uid=goal.get("uid"), at=t, way=k, y=y)
        self.cool[tag] = t + 360
        agent.motion.reset_flight()
        agent.motion.last_launch = t
        return 3 + axis(dx), "leave_cycle"
