"""A progress-aware branch over the unchanged first candidate.
Choose frontiers in both directions. Depth alone cannot prove progress."""

from terrain import *
from defensive import Buffer


class Corridor:
    def __init__(self, agent):
        self.agent = agent
        self.events = []
        self.until = 0
        self.blocked_until = 0
        self.last = None
        self.backup = None
        self.last_stable = None
        self.lines = []
        self.turns = 0
        self.alternative = ""
        self.trace = []
        self.dirty = False
        self.pause = False
        self.owner = None
        self.executed = None
        self.passages = Counter()
        self.detour = None
        self.fallback_tick = -400
        self.last_impulse = -400

    def observe(self, s, t, event):
        if s["vy"] > 16:
            if t - self.last_impulse > 20:
                # A one-tick spring contact can fall between two decisions.
                # Its new take-off supersedes the earlier air target.
                self.agent.motion.leg = None
                self.agent.motion.flight.call = None
            self.last_impulse = t
        if event["dealt"]:
            self.until = 0
            self.last_stable = t

    def update(self, s, t, d, goal):
        if not goal:
            return
        self.alternative = ""
        g = self.agent.g
        here = g.current
        x, y = s["footX"], s["footY"]
        if self.last_stable is None:
            self.last_stable = t
        if s["grounded"] and here:
            q = round(x / 1.4), round(y * 2)
            if not self.passages[q]:
                self.last_stable = t
            self.passages[q] += 1
        if not s["grounded"]:
            return
        if t - self.last_stable > 160 and t >= self.blocked_until:
            self.until = t + 192
            self.blocked_until = self.until + 150
            self.turns += 1
            self.agent.motion.scout = None
        if t < self.until:
            self.agent.route.sample(s, t)
            key, label, p = self.agent.route.guide(s, t, goal)
            self.agent.motion.leg = None
            self.agent.motion.flight.call = None
            self.last = ("alternate", key, label, p)

    def redirect(self, s, t, plan):
        self.last = None
        goal = None
        if plan["task"] == "fight":
            goal = next((q for q in entities(s) if q["uid"] == plan.get("slot")), None)
        elif plan["task"] in ("explore", "reward", "exit", "gear"):
            goal = plan.get("object")
        if not goal or plan.get("base") == 98 or not self.agent.g.current:
            return plan
        # Recovery exists to reach an opponent. It cannot make further
        # progress once that opponent is in contact on accessible ground.
        if (
            getattr(self.agent, "options", {}).get("release_recovery")
            and plan["task"] == "fight"
            and s["grounded"]
            and not goal.get("immune")
            and goal["hp"] >= 1
            and abs(goal["dy"]) < 0.98
            and abs(goal["dx"]) < 1.5
            and s["rays"][side(sign(goal["dx"]))] > 0.56
            and self.agent.g.current.inside(goal["x"], 0.24)
        ):
            if t < self.until:
                plan["ended_recovery"] = "in_reach"
            self.until = 0
            self.last_stable = t
            return plan
        self.update(s, t, plan, goal)
        # A reachable downward passage is a more specific observation than
        # a stalled scalar distance to an actor many floors away.
        if goal["dy"] < -4.6 and (
            plan["nav"]
            in (
                "to_edge",
                "fall",
                "survey_lower",
                "search_fast",
                "to_hatch",
                "drop",
                "through_lower",
                "clear_edge",
                "continue_over_lip",
            )
            or self.agent.motion.leg
        ):
            self.until = 0
            self.last = None
            return plan
        if self.agent.upgrade and t - self.fallback_tick <= 65:
            self.until = 0
            self.last = None
            return plan
        if t < self.until and not s["grounded"]:
            self.agent.route.sample(s, t)
            cmd, reason, p = self.agent.route.guide(s, t, goal)
            self.last = ("alternate", cmd, reason, p)
        if self.last:
            _, cmd, reason, path = self.last
            plan.update(base=cmd, nav="recover_" + reason, path=path, recovery=self.turns)
        return plan

    def beyond(self, s, t, o, known):
        g = self.agent.g
        x, y = s["footX"], s["footY"]
        dx, dy = o["x"] - x, o["y"] - y
        d = sign(dx)
        if self.detour:
            wall, top, foot, k, expiry, method = self.detour
            if (
                t >= expiry
                or k * (x - wall) > 0.62
                or k * dx < 0
                or (y > top + 0.4 and method == "under")
                or y < foot - 1.65
                or abs(dx) < 2
            ):
                self.detour = None
        if not self.detour:
            r = s["rays"][side(d)]
            if abs(dx) <= 4.86 or r > min(8.6, abs(dx) - 0.7):
                return
            wall = x + r * d
            heights = g.wall.get(round(wall * 10), ())
            values = sorted(z * 0.1 for z in heights if y - 0.3 < z * 0.1 < y + 12.0)
            if not values or values[0] - y > 0.9:
                return
            top = values[0]
            for p in values[1:]:
                if p - top > 1.2:
                    break
                top = p
            if top - y <= 4.54:
                return
            foot = y
            if dy < -1.6:
                method = "under"
            elif g.current.kind == 2 and top - y > 4.5 and not any(m.y > y + 1.3 for m in known):
                method = "under"
            else:
                method = "over"
            self.detour = (wall, top, foot, d, t + 370, method)
        wall, top, foot, k, expiry, method = self.detour
        opts = []
        for m, (cost, u, path) in known.items():
            if not path or g.ban.get(path[0].key(), 0) > t:
                continue
            if method == "under":
                if m.y >= y - 0.7 or m.y > foot - 0.7:
                    continue
                # Search under the shelf, even via a fork away from the goal.
                score = abs(m.y - o["y"]) * 4.6 + m.dx(o["x"]) * 2.7 + 0.35 * cost
            else:
                if m.y <= y + 0.72 or m.y < foot + 1 or m.kind == 4 and y > m.y:
                    continue
                score = abs(wall - u) * 2.2 + 0.19 * cost - min(m.y - foot, 13) * 19
            opts.append((score, path))
        if opts:
            selected = min(opts, key=lambda q: q[0])[1]
            self.fallback_tick = t
            self.alternative = "around_" + method
            return selected
        if method == "over" and y >= top - 0.5 and k * (wall - x) > 0.25:
            # Stay committed across the fingers of a stepped ceiling until the
            # far side, even if the immediate actor is now below the player.
            r = s["rays"][side(k)]
            near = x + k * r
            if r < 5.85:
                heights = g.wall.get(round(near * 10), ())
                tip = max(
                    (z * 0.1 for z in heights if y + 0.36 < z * 0.1 < y + 4.74), default=y + 2.94
                )
                distance = max(0.55, min(4.42, tip - y + 0.22))
                dest = Deck(min(near, near + k * 2.6), max(near, near + k * 2.6), y + distance, 5)
                e = Link(
                    g.current,
                    dest,
                    "vault",
                    g.current.secure(near, 0.42),
                    dest.center(),
                    55,
                    0,
                    0.74,
                )
                self.fallback_tick = t
                return (e,)
            if g.current.inside(x + 0.53 * k):
                self.fallback_tick = t
                return (Link(g.current, g.current, "walk", x + k * 1.5, x + k * 1.5, 18, 0, 0.3),)
        if method == "under" and g.current.kind == 2:
            self.fallback_tick = t
            return (Link(g.current, Deck(x - 0.8, x + 0.8, y - 3, 0), "drop", x, x, 48, 0, 0.7),)
        return None

    def explore_high(self, s, t, o, known, proposed):
        g = self.agent.g
        n = g.current
        if not n:
            return
        x, y = s["footX"], s["footY"]
        dx = o["x"] - x
        dy = o["y"] - y
        side0 = sign(dx)
        r = s["rays"][side(side0)]
        if abs(dx) < 6.0 or g.find(o["x"], o["y"], 0.47, 0.6) in known:
            return
        if n.kind == 2 and (-4.4 < dy < 3.7) and 1.0 < r < min(abs(dx) - 1.25, 7.3):
            # An elevated one-way stair with an obstructing vertical face.
            # Evaluate the next visible tread before dropping back to a
            # previously visited one, even if the distant actor is below us.
            ups = [
                (cost - 28 * (m.y - y), path)
                for m, (cost, px, path) in known.items()
                if m.kind == 2
                and m.y > y + 1.2
                and m.dx(x) < 3.8
                and path
                and path[0].mode == "rise"
                and not g.ban.get(path[0].key(), 0) > t
            ]
            if ups and any(m.kind == 2 and m.y < y - 0.7 and m.dx(x) < 2.7 for m in g.nodes):
                self.detour = (x + side0 * r, y + 1.55, y, side0, t + 270, "over")
                self.fallback_tick = t
                return min(ups, key=lambda z: z[0])[1]
        # Discard a planned step back over a drop when a known, clear
        # forward corridor is still available at the current height.
        if (
            n.kind == 1
            and dy < -4
            and abs(dx) > 9
            and abs(dx) > abs(dy) * 1.02
            and r >= 4.4
            and proposed
            and (proposed[0].target - x) * side0 < 0
        ):
            if n.inside(x + side0 * 1.5):
                return (Link(n, n, "walk", x, x + side0 * 2, 20, 0, 0.14),)
        if (
            n.kind == 2
            and g.current.span() < 3.0
            and self.detour
            and self.detour[-1] == "over"
            and t < self.detour[4]
        ):
            return self.beyond(s, t, o, known)

    def evaluate(self, s, t, o, known, proposed):
        if self.last_stable is None:
            self.last_stable = t
        if self.agent.continue_high:
            offered = self.explore_high(s, t, o, known, proposed)
            if offered:
                return offered
        # A local connection is final only if its destination is known. For a
        # distant goal, compare how far each visible direction can advance.
        g = self.agent.g
        n = g.current
        x, y = s["footX"], s["footY"]
        dx = o["x"] - x
        dy = o["y"] - y
        d = sign(dx)
        if (
            n
            and n.kind == 2
            and not (
                self.agent.upgrade
                and self.detour
                and self.detour[-1] == "over"
                and t < self.detour[4]
            )
            and o["y"] < y - 3.5
            and (not proposed or proposed[0].mode in ("drop", "fall"))
        ):
            return proposed
        if not n or proposed == ():
            return proposed
        if proposed and proposed[0].mode in ("settle", "vault", "span"):
            return proposed
        dest = g.find(o["x"], o["y"], 0.55, 0.73)
        if self.agent.upgrade and (dest is None or dest not in known):
            detour = self.beyond(s, t, o, known)
            if detour:
                return detour
        if dest is not None and dest in known:
            return proposed
        r = s["rays"][side(d)]
        ahead = (n.edge(d) - x) * d
        last = proposed[0] if proposed else None
        near_uid = o.get("uid") is not None
        self.alternative = ""
        # Keep a validated upward or downward step when it actually advances.
        if (
            last
            and (last.target - x) * d > 0
            and abs(last.dst.y - o["y"]) < abs(dy) + 0.4
            and last.risk < 3.5
            and abs(last.target - o["x"]) < abs(dx)
        ):
            return proposed
        if abs(dx) < 4.32 and not (r < 2 and abs(dx) > 2.55):
            return proposed
        if abs(dy) > 4.75 and abs(dx) < abs(dy) * 1.42:
            # A second floor behind the current retaining wall is still
            # unobservable. Only cross a wall when both ends are closed.
            if dy > 0:
                return proposed
            sealed = all(g.blocked(n.edge(k), y, k) for k in (-1, 1))
            if not sealed and not (r < 1.32 and not g.traces):
                return proposed
        if dy > 3.6 and any(z.dst.y > n.y + 1.6 for z in g.traces):
            return proposed
        if last and last.mode == "pad" and dy > 2.2:
            return proposed
        if abs(dx) < 5.6 and abs(dy) < 1.4 and n.inside(o["x"], 0.5):
            return proposed
        forward = [
            q
            for q in g.traces
            if (q.target - x) * d > 0.5
            and q.mode in ("rise", "bridge", "walk", "pad", "bounce")
            and q.risk < 2.5
            and g.ban.get(q.key(), 0) <= t
        ]
        if forward:
            goal = min(
                forward,
                key=lambda e: (
                    e.cost * 0.39
                    + abs(o["x"] - e.target) * 9
                    + abs(o["y"] - e.dst.y) * 7
                    + g.edge_errors[e.key()] * 30
                ),
            )
            if (
                goal.mode == "bridge"
                and goal.dst.y < y - 0.5
                and s["rays"][side(d)] < abs(goal.target - x) - 0.32
            ):
                pass
            elif goal.mode == "pad" and dy < 0:
                pass
            elif goal.dst.y - y > 4.65 and goal.mode != "bounce":
                pass
            elif goal.dst.y - y > -0.5 or goal.mode == "bridge" and ahead < 3.6:
                self.alternative = "advance_deck"
                return (goal,)
        if r < min(abs(dx) - 0.4, 7.3):
            # Check the top of the visible face. A wall continuing beyond
            # double-jump height suggests a passage below the current platform.
            wall = x + d * r
            sidewall = g.wall.get(round(10 * wall), ())
            below = [h / 10 for h in sidewall if y + 0.28 < h / 10 < y + 6.2]
            h = max(below, default=y + 0.92)
            above = h - y
            if above > 4.52 or (n.kind == 2 and above > 3.92 and t - self.last_stable > 68):
                if n.kind == 2 and g.headroom(x, y) > 1 and r < 2.3:
                    self.alternative = "bypass"
                    target = Deck(x - 0.72, x + 0.72, y - 2.65, 0)
                    return (Link(n, target, "drop", x, x + 0.7 * d, 34, 0, 0.68),)
            else:
                target = Deck(min(wall, wall + 3 * d), max(wall, wall + 3 * d), h + 0.15, 5)
                e = g.edge(n, target, x, t)
                if e and g.ban.get(e.key(), 0) <= t and e.mode == "rise":
                    self.alternative = "access_lip"
                    return (e,)
        if r > 1.2 and ahead > 1.14:
            self.alternative = "advance_surface"
            p = x + d * min(4.0, ahead - 0.18, r - 0.41)
            return (Link(n, n, "walk", x, p, 12 * abs(p - x), g.price(p, y, t), 0.1),)
        if r > 0.65 and ahead < 1.4:
            candidates = [
                e for e in g.traces if e.mode == "fall" and (e.depart - x) * d > 0 and e.risk < 4.3
            ]
            if candidates:
                self.alternative = "continue_down"
                return (
                    min(
                        candidates,
                        key=lambda q: abs(q.dst.y - o["y"]) + abs(q.target - o["x"]) + q.risk,
                    ),
                )
            if dy < 1.1:
                self.alternative = "explore_lip"
                self.agent.motion.scout = (d, y, t + 100)
                return (Link(n, n, "walk", x, x + d * 1.8, 20, 0, 0.76),)
        return proposed


class Extended:
    def __init__(self, mode, nets=None):
        self.experiment = mode
        self.upgrade = mode in ("ridge", "ridgeguard", "ridgefast", "climbguard")
        self.continue_high = mode == "climbguard"
        if self.upgrade:
            mode = "path" if mode == "ridge" else "pathguard"
        self.routing = mode.startswith("path")
        self.add_guard = mode in ("pathguard", "pathboth", "pathquick")
        native = {
            "path": "burst",
            "pathguard": "burst",
            "paths": "simple",
            "pathlearn": "learn",
            "pathboth": "burst",
            "pathquick": "burst",
        }.get(mode, mode)
        super().__init__(native, nets)

    def reset_area(self):
        super().reset_area()
        self.corridor = Corridor(self)
        self.heal_ticks = []
        self.confirmed_gain = 0
        self.started = None
        self.wait_until = -1
        self.cap_seen = 100.0
        self.phasebuffer = None
        self.latest_contact = -200
        if self.add_guard:
            config = read(Path(__file__).resolve().parents[2] / "configs/normal/phasepriors.json")
            phases = config["profiles"]
            extension = getattr(self, "options", {}).get("windows")
            if extension:
                updated = read(
                    Path(__file__).resolve().parents[2] / "configs/normal" / (extension + ".json")
                )
                assert not set(updated["profiles"]) & set(phases)
                phases = {**phases, **updated["profiles"]}
            self.phasebuffer = Buffer(phases)

    def observe(self, s, t):
        self.cap_seen = s.get("maxHp", self.cap_seen)
        if self.started is None:
            self.started = t
        super().observe(s, t)

    def tick(self, b, s, t):
        ev = super().tick(b, s, t)
        self.corridor.observe(s, t, ev)
        if self.phasebuffer:
            self.phasebuffer.tick(t, ev["dash"])
        if ev["ledger"]["heal"]:
            self.heal_ticks.append((t, ev["ledger"]["heal"]))
        if ev["loss"]:
            self.latest_contact = t
        return ev

    def objective(self, s, t):
        task, o = super().objective(s, t)
        if task == "exit" and self.routing and o["popup"] and self.claim_tick is not None:
            # A stray coin cannot prove the reward has arrived. Require the
            # collection interval and a settled purse before the interaction.
            if (
                self.claimed == "GoldReward"
                and (t - self.claim_tick < 88 or t - self.last_gold < 20)
                and t - self.claim_tick < 165
            ):
                return "confirm_gold", None
            if len(self.heal_ticks) >= 2:
                earlier, last = self.heal_ticks[-2:]
                period = last[0] - earlier[0]
                if (
                    last[1] == earlier[1]
                    and 120 <= period <= 360
                    and s["hp"] < self.cap_seen
                    and t - self.started < 3450
                ):
                    nxt = last[0] + period
                    if t < nxt <= t + 185 and t - self.claim_tick < 350:
                        return "confirm_healing", None
        return task, o

    def route_to(self, s, t, o, known):
        p = super().route_to(s, t, o, known)
        return self.corridor.evaluate(s, t, o, known, p) if self.routing else p

    def mission(self, s, t):
        q = super().mission(s, t)
        if self.routing:
            q = self.corridor.redirect(s, t, q)
            q["forward_plan"] = self.corridor.alternative
        return q

    def defend(self, s, t, d):
        vote = super().defend(s, t, d)
        if self.phasebuffer:
            vote = self.phasebuffer.pick(s, t, d, vote, self)
            d["proactive"] = self.phasebuffer.alert
        return vote
