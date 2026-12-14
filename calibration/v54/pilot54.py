"""Tactics inference uses only visible state, local geometry and causal history."""

from common54 import *
from navigation54 import LocalGraph, gates
from pilot52 import pack, CODES, inference, visible, History
from threat53 import arrival

sys.path.append(str(ROOT / "src/skulgym/tactics"))
from utility import manual, choose_np, NAMES, TYPES, SIGNS, CONFIG


def weights():
    p = ROOT / "reports-v5/model/actor.npz"
    if sha(p) != "41c8cdf6b24d8e73caf78aff2de8322b7c8626c553ac002dbad53c114f70401a":
        raise ValueError("low model fingerprint")
    with np.load(p, allow_pickle=False) as z:
        return dict(z)


DB = read(CFG / "enemies.json")["profiles"]


def pulse(s, speed):
    x = s["footX"]
    y = s["footY"]
    alerts = []
    for o in s["orbs"]:
        dx = o["x"] - x
        dy = o["y"] - y
        vx = o.get("vx")
        vy = o.get("vy")
        if vx is None or vy is None:
            continue
        eta = min(
            [
                r
                for r in (
                    arrival(dx, dy, vx - v, vy, s["halfWidth"], s["bodyHeight"])
                    for v in (0, min(0.3, max(-0.3, speed / 60)))
                )
                if r
            ],
            default=0,
        )
        if eta:
            alerts.append([o["src"], o["id"], eta])
    return alerts


def potential(q):
    k = q["kind"]
    wind = {"CarleonArcher": 60, "ForestKeeper": 96, "RootEnt": 60}.get(k, 45)
    scale = {"CarleonArcher": 121, "CarleonRecruit": 88, "ForestKeeper": 152}.get(k, 105)
    phase = max(0, round(scale * q["age"])) if q["clip"].startswith("Attack") else 0
    return phase, wind


def signal(q):
    phase, wind = potential(q)
    return dict(
        dx=q["dx"],
        dy=q["dy"],
        hp=q["hp"] * 41 / max(1, q["maxhp"]),
        face=q["face"],
        action="Attack" if phase else q["clip"],
        progress=(phase / wind) * 45 / 105 if phase else q["age"],
    )


def packed(s, actors):
    return dict(
        hp=s["hp"],
        face=s["facing"],
        mode=s["motionClip"] or s["actionType"] or "",
        progress=float(s["motionTime"] or 0),
        dash_ready=bool(s["dashReady"]),
        objects=[signal(q) for q in actors],
    )


class Board:
    """The immutable assignment and mutable roster never share an order."""

    def __init__(self, ids, arm, nets, theta, task="floor", scope="B"):
        if not ids or len(set(ids)) != len(ids):
            raise ValueError("assignment")
        self.goals = tuple(ids)
        self.seen = {}
        self.dead = set()
        self.absent = Counter()
        self.net = nets
        self.arm = arm
        self.theta = theta
        self.task = task
        self.scope = scope
        self.history = History()
        self.prev = {}
        self.head = np.zeros(12, np.float32)
        self.slot = None
        self.age = 0
        self.speed = 0.0
        self.route = LocalGraph()
        self.stale = 0
        self.last_dist = 999
        self.last_hp = 999
        self.last_cast = -200
        self.last_damage = -1
        self.last_hold = False
        self.blocked = {}
        self.edge = None
        self.after = False

    def register(self, s):
        if len(set(s["enemyIds"])) != len(s["enemyIds"]) or s["enemyCount"] > len(s["enemyIds"]):
            raise OverflowError("enemy sensor capacity")
        for q in entities(s):
            if q["uid"] in self.seen and self.seen[q["uid"]] != q["kind"]:
                raise ValueError("identity reuse")
            self.seen[q["uid"]] = q["kind"]

    def tick(self, s, d, tick):
        self.register(s)
        self.dead.update(d["deaths"])
        self.history.tick(d["dash"], s["dashReady"])
        if d["player_cast"]:
            self.last_cast = tick
        if d["dealt"]:
            self.last_damage = tick
        for k in self.seen:
            if k not in self.dead:
                self.absent[k] = 0 if k in s["enemyIds"] else self.absent[k] + 1

    def key(self, s, t, pool, pos, raw, signals, prior, ctx, commit=False):
        q = pool[pos]
        candidate = [j for j, v in enumerate(pool) if j != pos and abs(v["dy"]) < 1.5]

        def danger(j):
            a = signals[j]
            return -10 - float(a[7]) + 0.0001 * a[3] if a[6] and a[10] else a[3]

        other = min(candidate, key=danger, default=-1)
        obs = pack(raw, prior, ctx, pos, other, np.array([v["uid"] in self.goals for v in pool]))
        low = CODES[int(inference(self.net, obs[:80]).argmax())]
        code = low
        dx = q["dx"]
        r = abs(dx)
        face = s["facing"]
        direction = 2 if dx > 0 else 1
        if r > 1.60 and s["motionClip"] != "Dash":
            code = direction
            if r > 3.1 and dx * face > 0 and s["dashReady"]:
                code = direction + 6
        if abs(q["dy"]) < 1.25 and r < 1.52 and s["grounded"] and s["motionClip"] != "Dash":
            if r > 0.3 and dx * face < 0 and not s["motionClip"]:
                code = direction
            elif t - self.last_cast > 34 and not s["motionClip"]:
                code = 9 + direction
        return code, low, pool[other]["uid"] if other >= 0 else None

    def act(self, s, t):
        self.register(s)
        self.route.sample(s, t)
        pool = sorted(
            [a for a in entities(s) if a["hp"] > 0 and a["uid"] not in self.dead],
            key=lambda a: list(self.seen).index(a["uid"]),
        )
        both = tuple(q["uid"] for q in pool)
        if len(both) > 24:
            raise OverflowError("unknown overflow")
        mode = self.arm
        alerts = pulse(s, self.speed)
        eta = min([v[2] for v in alerts], default=0)
        if not pool:
            self.history.last = 0
            return dict(
                t=t,
                slot=None,
                other=None,
                code=0,
                base=0,
                low=0,
                reason="await_wave",
                candidates=[],
                warning=eta,
                alerts=alerts,
                switch=False,
                changed=False,
                hold=False,
                nav="stop",
            )
        stand = s["grounded"]
        body = packed(s, pool)
        raw = visible(body, self.history.last, self.speed)
        signals = raw[12:].reshape(-1, 12)
        prior = np.concatenate(
            [self.head, *[self.prev.get(a["uid"], np.zeros(12, np.float32)) for a in pool]]
        )
        cd = round(s["dashCd"] * 42)
        ctx = [cd / 42, self.history.window / 24, self.history.uses / 2, 0 < cd <= 4]
        rows = []
        plans = []
        for q in pool:
            uid = q["uid"]
            assigned = uid in self.goals
            path = self.route.plan(q)
            plans.append(path)
            enabled = assigned or self.after
            if self.scope == "B" and q["kind"] == "ForestKeeper" and q["dy"] <= 4.78:
                enabled = True
            if (
                self.scope == "C"
                and self.arm != "route"
                and abs(q["dy"]) < 1.5
                and abs(q["dx"]) < 2.3
            ):
                enabled = True
            if path["move"] == "unresolved" and not self.after:
                enabled = False
            if self.blocked.get(uid, 0) > t:
                enabled = False
            phase, wind = potential(q)
            meta = DB.get(q["kind"], {})
            rows.append(
                [
                    q["dx"],
                    q["dy"],
                    q["hp"],
                    q["face"],
                    phase,
                    wind,
                    q["width"] / 2,
                    TYPES.get(q["kind"], 0),
                    path["cost"],
                    path["risk"],
                    int(enabled),
                    meta.get("prior", 0.5),
                    q["vx"] / 60,
                    path["confidence"] if meta.get("confidence") == "limited" else 0.45,
                ]
            )
        arr = np.asarray(rows, np.float32)
        player = np.array(
            [
                s["facing"],
                cd,
                4 * int(s["motionClip"] == "Dash"),
                s["motionClip"] in ("AttackA", "AttackB"),
            ],
            np.float32,
        )
        previous = self.slot
        active = previous in both
        curr = both.index(previous) if active else -1
        replan = self.stale >= CONFIG["patience"]
        if replan and curr >= 0 and self.after:
            self.blocked[previous] = t + 24
            arr[curr, 10] = 0
            self.stale = 0
        choice = "near" if mode in ("route", "neutral", "continue", "room") else mode
        if mode == "room" and self.after:
            choice = "utility"
        idx, scores, features, cost, reason = choose_np(
            arr, player, curr, self.age, self.theta, choice, replan
        )
        if (
            previous is not None
            and previous not in self.dead
            and not active
            and self.absent[previous] <= 4
        ):
            idx = -1
            reason = "temporary_missing"
        if idx < 0:
            self.history.last = 0
            self.head = raw[:12].copy()
            self.prev = {u: p.copy() for u, p in zip(both, signals)}
            return dict(
                t=t,
                slot=None,
                other=None,
                code=0,
                low=0,
                base=0,
                nav="pause",
                reason=reason,
                warning=eta,
                alerts=alerts,
                candidates=[],
                changed=False,
                switch=False,
                hold=False,
            )
        q = pool[idx]
        uid = q["uid"]
        path = plans[idx]
        change = bool(active and uid != previous)
        base, low, second = self.key(s, t, pool, idx, raw, signals, prior, ctx)
        othercode = self.key(s, t, pool, curr, raw, signals, prior, ctx)[0] if change else base
        nav = "combat"
        if (
            not stand
            or abs(q["dy"]) > 0.7
            or path["move"] not in ("walk", "unresolved")
            or replan
            and abs(q["dx"]) > 1.5
        ):
            base, nav = self.route.navigate(s, t, q, path, self.after)
        if (
            self.task == "beyond"
            and self.scope == "C"
            and s["grounded"]
            and abs(q["dx"]) > 1.7
            and base >= 6
        ):
            base = 1 if q["dx"] < 0 else 2
        impact = any(
            (
                0 < a[4] <= a[5]
                and a[5] - a[4] <= 7
                and a[7] != 3
                and abs(a[1]) < 1.2
                and -0.6 <= (-a[0] - 0.067) * a[3] <= 1.7
            )
            for a in rows
        )
        final = base
        protect = "none"
        hold = False
        if body["mode"] == "Dash" and 1 <= eta <= 5 and 9 <= base <= 11 and not self.last_hold:
            final = 0
            hold = True
            protect = "hold"
        elif (
            ((eta and eta <= 10) or impact)
            and s["dashReady"]
            and body["mode"] != "Dash"
            and nav not in ("jump", "second_jump")
        ):
            final = 6
            protect = "projectile" if eta and eta <= 10 else "melee"
        if not stand and final == 0 and nav == "air_adjust" and abs(q["dx"]) > 3:
            final = 1 if q["dx"] < 0 else 2
        self.last_hold = hold
        if change or curr < 0:
            self.stale = 0
            self.age = 0
        distance = math.hypot(q["dx"], q["dy"])
        self.stale = (
            self.stale + 1
            if self.slot == uid and distance >= self.last_dist - 0.04 and q["hp"] >= self.last_hp
            else 0
        )
        self.last_dist = distance
        self.last_hp = q["hp"]
        self.slot = uid
        self.age += 1
        self.history.last = final
        self.head = raw[:12].copy()
        self.prev = {u: p.copy() for u, p in zip(both, signals)}
        trace = [
            dict(
                uid=a["uid"],
                kind=a["kind"],
                goal=a["uid"] in self.goals,
                valid=bool(arr[i, 10]),
                score=float(scores[i]),
                eta=round(float(cost[i]), 3),
                path=plans[i],
                terms=features[i].tolist(),
                parts=(features[i] * self.theta[:9] * np.asarray(SIGNS)).tolist(),
            )
            for i, a in enumerate(pool)
        ]
        return dict(
            t=t,
            slot=uid,
            other=second,
            previous=previous,
            code=final,
            base=base,
            low=low,
            nav=nav,
            reason="replan" if replan else reason,
            candidates=trace,
            warning=eta,
            alerts=alerts,
            hold=hold,
            switch=change,
            old_key=othercode,
            changed=change and othercode != final and protect == "none",
            protect=protect,
            defensive_change=base != final,
            missing=sorted(k for k in self.seen if k not in both and k not in self.dead),
            score=float(scores[idx]),
            margin=float(scores[idx] - scores[curr]) if curr >= 0 else None,
        )
