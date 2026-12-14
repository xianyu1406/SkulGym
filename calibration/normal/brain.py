"""One task owner and an observation-only set of tactics for rooms and encounters."""

from steer import *
from policy56 import Agent, Runner
from control55 import visible, packed, Board, potential, DB
from progress55 import available
from travel55 import waypoint
from instant import Expanded
from advance import Extended


def make_runner(arm, s, need, limit, nets=None):
    return (
        Runner(arm, s, need, limit, nets)
        if arm in ("A", "B", "C", "D")
        else Room(arm, s, need, limit, nets)
    )


class Room(Runner, Expanded):
    def __init__(self, arm, s, need=1, limit=3800, nets=None):
        super().__init__("A", s, need, limit, nets)
        self.c = Chosen(arm, self.c.nets)
        self.c.observe(s, 0)


class Brain(Agent):
    def __init__(self, mode, nets=None):
        if mode not in ("probe", "joint", "learn", "simple", "guard", "burst", "skilled"):
            raise ValueError(mode)
        self.strategy = mode
        super().__init__("A", nets)

    def reset_area(self):
        super().reset_area()
        self.g = Graph()
        self.motion = Motion(self.g, self.strategy)
        self.decided = None
        self.focus = None
        self.cue = 0
        self.stale = 0
        self.f.last_damage = -200
        self.f.last_cast = -200
        self.prev_slot = None
        self.actor_sites = {}
        self.samples = []
        self.defer = {}
        self.last_reset = -500
        self.recoveries = 0
        self.recalculate = None
        self.shot_ready = False
        self.thrown = -500
        self.last_cast = -500
        self.old_aim = 0
        self.skills = True if self.strategy in ("burst", "skilled") else False

    def observe(self, s, t):
        super().observe(s, t)
        self.g.trace(s, t)
        self.shot_ready = bool(
            s["skill1Ready"] and s["skill1"] == "SkullThrowing" and not s.get("hasLooseHead")
        )
        self.loose = bool(s.get("hasLooseHead"))

    def tick(self, b, s, t):
        ev = super().tick(b, s, t)
        self.motion.flight.observe(s, t, ev["dash"])
        if ev["ledger"]["damage"]:
            self.g.contact(b, s, t, ev["ledger"], self.seen)
        if ev["player_cast"]:
            self.last_cast = t
        if ev["dash"]:
            self.motion.last_dash = t
        return ev

    def local(self, s, t, pool, win):
        f = self.f
        f.goals = tuple(a["uid"] for a in pool)
        raw = visible(packed(s, pool), f.history.last, self.speed)
        prev = np.concatenate([f.head, *[f.prev.get(u, np.zeros(12, np.float32)) for u in f.goals]])
        sig = raw[12:].reshape(-1, 12)
        cd = round(s["dashCd"] * 42)
        aux = [cd / 42, f.history.window / 24, f.history.uses / 2, 0 < cd <= 4]
        base, low, other = Board.key(f, s, t, pool, win, raw, sig, prev, aux)
        f.head = raw[:12].copy()
        f.prev = {a["uid"]: r.copy() for a, r in zip(pool, sig)}
        return base, low, other

    def choose_target(self, s, t, pool, known):
        x, y = s["footX"], s["footY"]
        bests = []
        for i, a in enumerate(pool):
            floor = self.g.find(a["x"], a["y"], 0.52, 0.68)
            gap = abs(a["dx"]) + abs(a["dy"]) * 1.2
            if floor in known:
                cost, tx, path = known[floor]
                cost = cost + abs(a["x"] - tx) * 10.5
                if floor == self.g.current:
                    cost -= 22
            else:
                cost = gap * 11 + 72
                # A steady close actor above an open launch edge is provisional
                # landing evidence. Test once before taking a long detour down.
                if (
                    s["grounded"]
                    and 0.9 < a["dy"] < 4.64
                    and abs(a["dx"]) < 5.15
                    and abs(a["vy"]) < 0.25
                    and s["rays"][4] > a["dy"] + 0.43
                ):
                    cost = 14 + 5.8 * gap + 80 * int(t - self.g.failure_t < 50)
            age, wind = potential(a)
            immediate = abs(a["dy"]) < 1.1 and abs(a["dx"]) < 1.85
            priority = DB.get(a["kind"], {}).get("prior", 0.5)
            active = 0 < age <= wind
            score = (
                cost
                - 0.6 * min(40, max(0.0, 42.0 - a["hp"]))
                - 10 * priority
                - 20 * active
                - 16 * (a["uid"] == self.focus)
                - 75 * immediate
            )
            if not s["grounded"]:
                score = gap * 10 - 85 * (a["uid"] == self.focus) - 35 * immediate
            if a["vy"] < -4.0 and a["dy"] < -0.86 and s["grounded"]:
                score += 166
            if (
                a["dy"] > 4.72
                and s["grounded"]
                and s["rays"][4] < min(a["dy"] - 0.66, 4.5)
                and floor not in known
            ):
                score += 140
            if t < self.defer.get(a["uid"], -1) and not immediate:
                score += 580
            if a["maxhp"] < 1 or a["immune"]:
                score += 165
            bests.append(
                dict(
                    uid=a["uid"],
                    kind=a["kind"],
                    gap=round(gap, 3),
                    value=round(-score, 3),
                    eta=round(cost, 1),
                    cost=round(cost, 1),
                    valid=True,
                    urgent=active,
                )
            )
        pick = max(range(len(pool)), key=lambda i: bests[i]["value"])
        return pick, bests

    def span(self, s, t, o):
        g = self.g
        n = g.current
        x = s["footX"]
        y = s["footY"]
        tx = o["x"]
        ty = o["y"]
        d = sign(tx - x)
        edge = n.edge(d)
        if n.kind == 4 or abs(edge - x) > 2.55 or s["rays"][side(d)] < 3.2 or n.span() < 1.24:
            return
        # A strip extending below the foot, or a known gap. Keep the launch
        # variable relative to the sensed boundary, never a recorded coordinate.
        lower = [p for p in g.nodes if -5.2 < p.y - y < -1.1 and p.inside(edge + 0.85 * d, 0.55)]
        ahead = [
            p
            for p in g.nodes
            if (p.center() - edge) * d > 0 and abs(p.y - y) < 1.15 and 1.0 < p.dx(edge) < 9.0
        ]
        if not lower and not ahead:
            return
        target = min(ahead, key=lambda m: m.dx(edge), default=None)
        if not target:
            length = min(8.1, max(2.15, abs(tx - edge) - 1.88))
            future = edge + d * (length + 1.75)
            target = Deck(future - 1.75, future + 1.75, ty if abs(ty - y) < 0.26 else y, 5)
        dep = n.secure(target.center(), 0.35)
        if g.headroom(dep, y) < 1.4:
            return
        landing = target.secure(x, 1.08)
        e = Link(
            n,
            target,
            "span",
            dep,
            landing,
            80,
            g.price(landing, target.y, t),
            0.70 if target.kind == 5 else 0.18,
        )
        return e if g.edge_errors[e.key()] < 2 else None

    def route_to(self, s, t, o, known):
        g = self.g
        x, y = s["footX"], s["footY"]
        here = g.current
        tx = o["x"]
        ty = o["y"]
        dest = g.find(tx, ty, 0.55, 0.73)
        if o.get("vy", 0) < -4.0 and ty < y - 0.85 and here.dx(tx) < 1.65:
            # Airborne victim has not landed yet. A time-critical landing
            # far below can turn a confirmed hit into a fall for the player.
            return (Link(here, here, "settle", x, here.secure(x, 0.85), 4, 0, 0.65),)
        if (
            o.get("uid")
            and tx != x
            and abs(tx - x) > 3.35
            and abs(ty - y) < 1.5
            and not here.inside(tx)
            and self.strategy != "probe"
        ):
            link = self.span(s, t, o)
            if link:
                return (link,)
        if dest == here and dest:
            return ()
        if dest in known:
            return known[dest][-1]
        if abs(ty - y) < 0.59 and here.inside(tx, 0.65):
            return ()
        dx, dy = tx - x, ty - y
        direction = sign(dx)
        # Infer the lip of a climbable upper ledge from a vertical face.
        # The far end remains unverified until acquired in flight.
        reach = s["rays"][side(direction)]
        if (
            dy > 1.0
            and abs(dx) > 4
            and reach < abs(dx) - 0.18
            and reach < 9.8
            and reach > 0.32
            and (x + direction * reach - here.edge(direction)) * direction > -0.46
            and dy < 5.1
        ):
            wall = x + direction * reach
            hits = g.wall.get(round(wall * 10), ())
            upper = max((u * 0.1 for u in hits if 0 < u * 0.1 - y < dy + 0.3), default=-999.0)
            top = max(upper, y + 0.8, ty - 0.12)
            if upper > y + 0.65 and top - y < 4.64:
                m = Deck(
                    min(wall, wall + direction * 3.0), max(wall, wall + direction * 3.0), top, 5
                )
                v = g.edge(here, m, x, t)
                if v and g.ban.get(v.key(), 0) <= t and g.edge_errors[v.key()] < 3:
                    return (v,)
        if dy > 1.75 and abs(dx) > 2.8:
            # A solid shelf can start above the horizontal ray. Its visible
            # vertical side also suggests a lip even when no top has been seen.
            leads = []
            for a, pts in g.wall.items():
                w = a * 0.1
                offset = (w - x) * direction
                if (
                    not 0.45 < offset < min(9.8, abs(dx) + 0.48)
                    or (w - here.edge(direction)) * direction < -0.32
                ):
                    continue
                face = [v * 0.1 for v in pts if 0.40 < v * 0.1 - y < 4.88]
                if len(face) < 3:
                    continue
                tip = max(face)
                if tip - y > 4.54 or tip - y < 0.84 or min(face) > y + 2.48:
                    continue
                if any(tip + 0.05 < u * 0.1 < tip + 1.15 for u in pts):
                    continue
                high = tip + 0.12
                if g.headroom(w - 0.82 * direction, y) < high - y + 0.58:
                    continue
                target = Deck(min(w, w + direction * 2.88), max(w, w + direction * 2.88), high, 5)
                e = g.edge(here, target, x, t)
                if (
                    e
                    and not g.ban.get(e.key(), 0) > t
                    and g.edge_errors[e.key()] < 2
                    and g.price(e.target, high, t) < 3
                ):
                    leads.append((e.cost + abs(ty - high) * 9, e))
            if leads and (not any(e.dst.y > y + 0.63 for e in g.traces) or here.kind == 2):
                return (min(leads, key=lambda pair: pair[0])[1],)
        # Lack of a view over an adjacent step does not imply that we should
        # walk away to the only previously visited step at the actor's height.
        if (
            dest is None
            and 0.55 < dy <= 4.64
            and abs(o.get("vy", 0)) < 0.5
            and (not here.inside(tx, 0.35) or dy < 2.45)
            and abs(dx) > 1.0
        ):
            hypothesis = Deck(tx - 0.72, tx + 0.72, ty, 5)
            edge = g.edge(here, hypothesis, x, t)
            if edge and g.ban.get(edge.key(), 0) <= t and g.edge_errors[edge.key()] < 3:
                return (edge._replace(uncertainty=0.92),)
        # A floor exploration has an explicit termination event. An unconfirmed
        # alternative can no longer reverse the command at an arbitrary x cell.
        commit = self.motion.scout
        if (
            commit
            and abs(self.cue - t) <= 8
            and abs(commit[1] - y) < 0.55
            and t < commit[2]
            and dy < -3.5
            and here.kind == 1
            and s["rays"][side(commit[0])] > 0.58
            and not any(
                e.dst.kind == 2 and e.dst.y < y - 0.5 and (e.target - x) * commit[0] > 0
                for e in g.traces
            )
        ):
            return None
        if (
            dy < -4.3
            and here.kind == 1
            and here.span() > 4.0
            and not any(
                e.mode == "fall" and e.dst.kind == 2 and e.dst.y < y - 0.55 for e in g.traces
            )
        ):
            # Search for exposed ends before revisiting a blocked passage.
            # This estimate survives target changes on the same layer.
            ends = []
            for k in (-1, 1):
                end = here.edge(k)
                around = s["rays"][side(k)]
                open_way = around > abs(end - x) + 0.67 or around > 15.99
                closed = g.blocked(end, y, k)
                recently = t - self.motion.explored.get((round(y), k), -1000) < 350
                via = any(
                    e.mode == "fall" and (e.depart - x) * k > 0 and e.risk >= 1 for e in g.traces
                )
                value = (
                    6 * open_way
                    - 7 * closed
                    - 8 * recently
                    - 4 * via
                    + min(1, around * 0.1)
                    + 0.1 * (dx * k > 0)
                )
                ends.append((value, k))
            ends.sort()
            if (
                ends[1][0] > ends[0][0] + 2
                and ends[1][0] > 1.0
                and s["rays"][side(ends[1][1])] > 0.64
            ):
                self.motion.scout = (ends[1][1], y, t + 325)
                return None
        # Consider exploration of a visible corridor as an alternative to a known dead end.
        if (
            dy < -1.2
            and abs(dx) > 3
            and s["rays"][side(direction)] > 3.5
            and here.kind == 1
            and here.inside(x + direction * 2)
        ):
            seen_path = any(
                e.dst.kind == 2 and e.dst.y < y - 0.4 and e.dst.dx(x) < 2.8 for e in g.traces
            )
            worth = [
                e
                for e in g.traces
                if e.mode in ("drop", "fall") and (e.target - x) * direction > 0 and e.risk <= 1.0
            ]
            if (
                not seen_path
                and not (
                    self.motion.scout
                    and self.motion.scout[2] > t
                    and abs(self.motion.scout[1] - y) < 0.62
                )
                and not worth
                and g.seen[round((x + direction * 3.0) / 1.25), round(y * 2)] < 50
            ):
                self.motion.scout = (direction, y, t + 180)
                return None
        # Prefer a real continuation over an unsupported straight-line approach.
        alternatives = []
        for m, (cost, px, path) in known.items():
            if not path:
                continue
            gain = abs(dy) - abs(m.y - ty)
            across = abs(dx) - m.dx(tx)
            risk = g.price(px, m.y, t)
            if dy < -1 and (m.y > y - 0.42 or gain < -0.18):
                continue
            if (
                dy > 1.4
                and path[0].dst.y < y - 0.63
                and any(
                    edge.dst.y > y + 0.56 and g.ban.get(edge.key(), 0) <= t for edge in g.traces
                )
            ):
                continue
            if (
                dy > 1.3
                and m.y < y - 0.65
                and m.y < ty - 2.5
                and s["rays"][side(direction)] > 1.0
                and not any(p.dst.kind == 4 for p in path)
            ):
                continue
            if dy > 1 and m.y < y + 0.25 and gain < 0.3 and across < 2:
                continue
            if dy < -1 and m.y < ty - 1.25 and abs(dx) > 6 and across < 0.1:
                continue
            if abs(dy) < 1 and (across < 0.4 or m.y < y - 1.2 and abs(dx) > 2 and m.dx(tx) > 1):
                continue
            if m.y > max(y, ty) + 2.9 and m.dx(tx) > 2.2 and dy < 0.6:
                continue
            if m.kind == 4 and dy < 3:
                continue
            if gain < 0.55 and across < 0.5 and m.kind != 4:
                continue
            if (
                dy > 1
                and m.y > y
                and not m.inside(tx, 2.0)
                and abs(dx) < 1.7
                and abs(m.y - ty) > abs(dy) + 1
            ):
                continue
            h = m.dx(tx) * 4 + abs(px - tx) * 6 + abs(ty - m.y) * 14 + cost * 0.49 + risk * 7
            if (
                dy > 2.4
                and m.y < y - 0.6
                and any(e.dst.y > y + 1.2 and e.risk < 3 for e in g.traces)
            ):
                h += 180
            if (
                dy < -1.6
                and m.kind == 1
                and risk >= 1.0
                and not any(e.dst.y < m.y - 0.5 for e in path)
            ):
                if s["rays"][side(direction)] > 1.45 and (m.dx(tx) > 1 or m.y > ty + 1.7):
                    continue
            if m.kind == 4 and dy > 4.7:
                h -= 68
            if path[0].mode == "fall" and dy < 0 and m.y < ty - 2:
                h += 90
            if g.ban.get(path[0].key(), 0) > t:
                h += 400
            if dy < -3 and m.kind == 2:
                h -= 13
            alternatives.append((h, path))
        if alternatives:
            return min(alternatives, key=lambda q: q[0])[1]
        if dy > 4.72:
            # A finite double jump cannot reach the target directly. A nearby
            # intermediate deck may reveal an exit or an upward impulse, even
            # if the first landing ends lower than where we are standing.
            probes = []
            for e in g.traces:
                m = e.dst
                if e.mode not in ("bridge", "rise", "pad", "walk") or g.ban.get(e.key(), -1) > t:
                    continue
                if m.y < y - 2.3 or e.risk > 3.25:
                    continue
                age = t - g.seen_tick.get((round(e.target / 1.25), round(m.y * 2)), -500)
                if age < 115:
                    continue
                probes.append(
                    (
                        e.cost
                        + g.edge_errors[e.key()] * 70
                        - 30 * (m.kind in (2, 4))
                        - min(32, 0.03 * age),
                        e,
                    )
                )
            if probes:
                return (min(probes, key=lambda z: z[0])[1],)
        return None

    def can_throw(self, s, t, a):
        if not self.skills or not self.shot_ready or t - self.thrown < 20:
            return False
        dx = a["dx"]
        dist = abs(dx)
        face = sign(dx)
        same_alt = abs(a["dy"]) < 0.62 and abs(a["vy"]) < 4
        ready = not s["motionClip"] or (
            s["motionClip"] in ("AttackA", "AttackB") and t - self.last_cast >= 2
        )
        if not (
            ready
            and same_alt
            and s["grounded"]
            and s["facing"] == face
            and s["rays"][side(face)] > dist - 0.35
        ):
            return False
        return (
            0.48 < dist < 5.65
            and a["hp"] >= 15
            or 0.42 < dist < 2.0
            and a["hp"] >= 10
            and t - self.f.last_damage > 90
        )

    def fight(self, s, t, a, code):
        # On a short deck an unbounded network dash can turn a valid hit into
        # a long hazardous fall. Retain its attack/dash choices on enough support.
        x = s["footX"]
        p = self.g.current
        dx = a["dx"]
        if self.can_throw(s, t, a):
            return 12 + move(sign(dx)), "throw"
        if abs(dx) > 1.56:
            d = sign(dx)
            if (
                abs(dx) > 3.36
                and p.inside(x + d * 3.18)
                and self.motion.dash(s, t, dx)
                and s["rays"][side(d)] > 3.1
            ):
                return 6 + move(d), "close_dash"
            if s["rays"][side(d)] < 0.59 and abs(dx) > 1.97 and self.motion.can_jump(s, t):
                return 3 + move(d), "climb_obstacle"
            return move(d), "advance"
        f = s["facing"]
        if 6 <= code <= 8:
            d = f if code == 6 else sign(code % 3 - 1.5)
            if not p.inside(x + 2.82 * d, -0.08):
                code = 9 + axis(dx, 0.20)
        if not s["motionClip"] and abs(dx) < 1.43:
            if abs(dx) > 0.22 and dx * f < 0:
                code = axis(dx)
            elif code <= 5 or t - self.f.last_cast > 25:
                code = 9 + axis(dx, 0.37)
        if (
            s["motionClip"] in ("AttackA", "AttackB")
            and abs(dx) < 1.50
            and dx * f > -0.25
            and code < 6
        ):
            code = 9
        return code, "melee"

    def mission(self, s, t):
        g = self.g
        g.update(s, t)
        self.motion.info = {}
        base = 0
        low = other = None
        target = None
        key = None
        choice = []
        if s["blocked"]:
            return dict(task="locked", base=0, nav="locked")
        fight = self.wave.kind == "engaged" and not getattr(self, "travel_only", False)
        pool = [v for v in entities(s) if v["hp"] > 0 and v["uid"] not in self.dead]
        if getattr(self.wave, "devices", None):
            tangible = [v for v in pool if v["uid"] not in self.wave.devices]
            if tangible:
                pool = tangible
        # Commands are decided from the actor set and live observations only.
        known = g.search(s["footX"], t) if s["grounded"] else {}
        self.recalculate = None
        if s["grounded"] and not hold(s) and self.samples and t - self.last_reset > 130:
            window = [q for q in self.samples if t - q[0] <= 144]
            if (
                len(window) >= 30
                and t - self.f.last_damage > 124
                and t - self.g.last_expand > 124
                and max(a[1] for a in window) - min(a[1] for a in window) < 2.4
                and max(a[2] for a in window) - min(a[2] for a in window) < 1.1
            ):
                self.last_reset = t
                self.recoveries += 1
                if self.focus is not None:
                    self.defer[self.focus] = t + 152
                self.motion.scout = None
                self.recalculate = dict(
                    since=window[0][0], last=self.focus, attempt=self.recoveries
                )
        if fight and pool:
            task = "fight"
            win, choice = self.choose_target(s, t, pool, known)
            target = pool[win]
            key = target["uid"]
            base, low, other = self.local(s, t, pool, win)
        elif fight:
            return dict(task="occluded", base=0, nav="occluded")
        else:
            task, target = self.objective(s, t)
            if not target:
                return dict(task=task, base=0, nav="wait")
            if task in ("reward", "gear", "exit") and target["popup"] and s["grounded"]:
                if task != "gear" and any(
                    q["category"] == "DroppedGear" and q["popup"] and available(q) for q in obj(s)
                ):
                    return dict(
                        task=task,
                        base=2 if target["dx"] >= 0 else 1,
                        nav="separate_prompts",
                        object=target,
                    )
                return dict(
                    task=task,
                    base=98 if t - self.last_use >= 12 else 0,
                    nav="interact",
                    object=target,
                )
        changed = self.focus != key
        if changed and self.motion.scout and t - self.cue > 60:
            self.motion.scout = None
        self.focus = key
        if not s["grounded"]:
            code, nav = self.motion.steer(s, t, target)
        else:
            if g.pending is None:
                self.motion.reset_flight()
            path = self.route_to(s, t, target, known)
            g.sequence = list(path or ())
            near = fight and abs(target["dx"]) < 1.60 and abs(target["dy"]) < 0.97
            if near or path == ():
                if fight:
                    code, nav = self.fight(s, t, target, base)
                else:
                    dx = target["dx"]
                    d = sign(dx)
                    if (
                        abs(dx) > 4.5
                        and self.motion.dash(s, t, dx)
                        and g.current.inside(s["footX"] + 3.1 * d)
                        and s["rays"][side(d)] > 3
                    ):
                        code, nav = 6 + move(d), "step_fast"
                    else:
                        code, nav = move(d), "step"
            elif path:
                code, nav = self.motion.execute(s, t, target, path[0])
            else:
                code, nav = self.motion.explore(s, t, target)
                self.cue = t
        details = self.motion.info | dict(
            path=[z.row() for z in g.sequence], destination=(target["x"], target["y"])
        )
        return dict(
            task=task,
            nav=nav,
            base=int(code),
            low=low,
            other=other,
            slot=key,
            candidates=choice,
            changed=changed,
            object=target if not fight else None,
            path=details,
        )

    def defend(self, s, t, d):
        code, reason, eta, impact = super().defend(s, t, d)
        if s["grounded"] and 6 <= code <= 8 and self.g.current:
            dx = s["facing"] if code == 6 else (-1 if code == 7 else 1)
            x = s["footX"]
            if not self.g.current.inside(x + 2.84 * dx, -0.12):
                if self.g.current.inside(x - 2.84 * dx, -0.12) and reason == "evade":
                    return 6 + move(-dx), "reverse_guard", eta, impact
                if reason == "evade" and self.motion.can_jump(s, t):
                    return 3, "vertical_guard", eta, impact
                return (d["base"] if not 6 <= d["base"] <= 8 else 0), "edge_brake", eta, impact
        if (
            not s["grounded"]
            and self.motion.leg
            and reason == "evade"
            and abs(self.motion.leg.target - s["footX"]) < 1.8
        ):
            return d["base"], "keep_landing", eta, impact
        return code, reason, eta, impact

    def act(self, s, t):
        d = super().act(s, t)
        g = self.g
        goal = self.motion.leg
        d.update(
            flight=self.motion.flight.call,
            routes=[z.row() for z in g.traces],
            edge_result=g.route_record,
            graph_edges=len(g.crossings),
            known_cells=len(g.seen),
            surfaces=len(g.nodes),
            site=g.current if s["grounded"] else None,
        )
        d["throw_ready"] = self.shot_ready
        if d["code"] in (12, 13, 14):
            self.thrown = t
        d["rerank"] = self.recalculate
        self.samples = (self.samples + [(t, s["footX"], s["footY"])])[-48:]
        g.route_record = None
        if d["base"] != d["code"] and d["nav"] in ("rise", "bridge", "drop", "fall", "pad"):
            if g.pending and g.pending["t"] == t:
                g.pending = None
            self.motion.reset_flight()
        return d


class Chosen(Extended, Brain):
    """Shared actor for the extended room effort and chapter controller."""

    pass
