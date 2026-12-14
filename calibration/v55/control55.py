"""A single task owner for all stages. Policy never receives a trial identifier or seed."""

from common55 import *
from pilot54 import (
    Board,
    weights,
    packed,
    visible,
    potential,
    History,
    pack,
    CODES,
    manual,
    DB,
    TYPES,
    pulse,
)
from threat53 import Tracker, predict, context, options, warn
from utility import score
from travel55 import Travel, xy, waypoint, delta
from progress55 import Wave, available
from evidence54 import receipt

PROFILES = read(CFG / "profiles.json")

PUBLIC = "frame enemyCount enemyIds enemyNames enemyMotionClips enemies x y vx vy footX footY bodyHeight halfWidth dashReady dashCd facing motionClip actionType motionTime hp taken grounded airJumpCount playerId rays orbs events dt objects objectNames objectCount blocked items gold cleared".split()


def observed(state):
    # Explicit capability boundary. No route, exit types, map, trial, seed or simulation labels.
    return {k: state[k] for k in PUBLIC}


def features(pool, paths, s, prev, stale, theta):
    data = []
    for a, p in zip(pool, paths, strict=True):
        kind = a["kind"]
        meta = DB.get(kind, {})
        age, wind = potential(a)
        data.append(
            [
                a["dx"],
                a["dy"],
                a["hp"],
                a["face"],
                age,
                wind,
                a["width"] / 2,
                TYPES.get(kind, 0),
                p["cost"],
                p["risk"],
                1,
                meta.get("prior", 0.55),
                a["vx"] / 60,
                p["confidence"] if meta.get("confidence") == "limited" else 0.45,
            ]
        )
    rows = np.array(data, np.float32)
    inc = np.array([a["uid"] == prev for a in pool])
    cd = round(s["dashCd"] * 42)
    player = np.array(
        [
            [
                s["facing"],
                cd,
                4 * int(s["motionClip"] == "Dash"),
                s["motionClip"] in ("AttackA", "AttackB"),
            ]
        ],
        np.float32,
    )
    u, terms, eta, urgent = score(rows[None], player, inc[None], theta[None])
    gap = np.abs(rows[:, 0]) + np.abs(rows[:, 1]) * 0.9
    risk = terms[0, :, 7]
    # Room cost has no deadline input. Retreat cost and pursuit stagnation are causal.
    value = (
        u[0]
        - 0.10 * np.minimum(eta[0] / 120, 3)
        - 0.14 * inc * min(1, stale / 16)
        - 0.07 * terms[0, :, 8] * risk
    )
    model_rows = np.column_stack([terms[0], rows[:, [0, 1, 3, 4]] / [8.0, 4.0, 1.0, 60.0]])
    return gap, value, terms[0], eta[0], model_rows.astype(np.float32)


def mlp(data, network):
    for i in (0, 2, 4):
        data = data @ network[f"{i}.weight"].T + network[f"{i}.bias"]
        if i != 4:
            data = np.tanh(data)
    return data[:, 0]


def models():
    nets = dict(low=weights(), guard=dict(np.load(V53 / "model/guard.npz")))
    for n in ("critic", "student"):
        if (CFG / (n + ".npz")).exists():
            nets[n] = dict(np.load(CFG / (n + ".npz")))
    return nets


class Fighter:
    def __init__(self, net, arm):
        self.net = net["low"]
        self.rankers = net
        self.arm = arm
        self.history = History()
        self.prev = {}
        self.head = np.zeros(12, np.float32)
        self.last_cast = -200
        self.last_damage = -200
        self.slot = None
        self.stale = 0
        self.best = None
        self.old_hp = 0
        self.blocked = {}
        self.theta = manual()

    def act(self, s, t, pool, route, speed):
        paths = [route.plan(a) for a in pool]
        gap, value, terms, eta, z = features(pool, paths, s, self.slot, self.stale, self.theta)
        if self.arm in ("near", "neural_hold", "no_hold"):
            values = -gap
        elif self.arm == "critic":
            values = -mlp(z, self.rankers["critic"]) - 0.18 * np.abs(z[:, 10])
        elif self.arm == "student":
            values = -mlp(z, self.rankers["student"]) - 0.11 * np.abs(z[:, 10])
        else:
            values = value
        if self.stale >= 25:
            self.blocked[self.slot] = t + 68
            self.stale = 0
            self.best = None
        ok = np.array([self.blocked.get(q["uid"], 0) <= t for q in pool])
        if not np.any(ok):
            ok[:] = True
        win = int(np.argmax(np.where(ok, values, -1e6)))
        a = pool[win]
        u = a["uid"]
        distance = float(gap[win])
        switched = u != self.slot
        if switched or self.best is None or a["hp"] < self.old_hp or distance < self.best - 0.18:
            self.best = distance
            self.stale = 0
        else:
            self.stale += 1
        self.old_hp = a["hp"]
        self.slot = u
        self.goals = tuple(o["uid"] for o in pool)
        raw = visible(packed(s, pool), self.history.last, speed)
        prev = np.concatenate(
            [self.head, *[self.prev.get(o["uid"], np.zeros(12, np.float32)) for o in pool]]
        )
        sig = raw[12:].reshape(-1, 12)
        cd = round(s["dashCd"] * 42)
        aux = [cd / 42, self.history.window / 24, self.history.uses / 2, 0 < cd <= 4]
        base, low, other = Board.key(self, s, t, pool, win, raw, sig, prev, aux)
        self.head = raw[:12].copy()
        self.prev = {a["uid"]: q.copy() for a, q in zip(pool, sig)}
        path = paths[win]
        nav = "combat"
        if (
            not s["grounded"]
            or abs(a["dy"]) > 0.7
            or path["move"] not in ("walk", "unresolved")
            or self.stale > 11
            and abs(a["dx"]) > 1.5
        ):
            base, nav, path = route.guide(s, t, a, path)
        cand = [
            dict(
                uid=o["uid"],
                kind=o["kind"],
                gap=round(float(gap[j]), 3),
                value=round(float(values[j]), 5),
                eta=round(float(eta[j]), 1),
                cost=round(float(terms[j, 7]), 4),
                terms=np.round(terms[j], 5).tolist(),
                valid=bool(ok[j]),
            )
            for j, o in enumerate(pool)
        ]
        return dict(
            task="fight",
            nav=nav,
            base=base,
            low=low,
            slot=u,
            other=other,
            changed=switched,
            path=path,
            candidates=cand,
        )


class Controller:
    def __init__(self, arm="near", nets=None):
        self.nets = nets if nets is not None else models()
        self.arm = arm
        self.f = Fighter(self.nets, arm)
        self.speed = 0.0
        self.t = 0
        self.reset_area()

    def reset_area(self):
        self.route = Travel()
        self.wave = Wave()
        self.seen = {}
        self.dead = set()
        self.track = Tracker()
        self.claimed = None
        self.claim_tick = None
        self.gear = None
        self.picked = False
        self.gold_seen = 0
        self.last_gold = -999
        self.tries = Counter()
        self.last_use = -100
        self.no_prompt = Counter()
        self.ignored = {}
        self.danger_sites = []
        self.held = False
        self.interrupted = None
        self.f.prev = {}
        self.f.slot = None
        self.f.blocked = {}
        self.f.stale = 0

    def observe(self, s, t):
        s = observed(s)
        if s["enemyCount"] != len(s["enemyIds"]) or len(set(s["enemyIds"])) != len(s["enemyIds"]):
            raise ValueError("entity overflow")
        for uid, kind in zip(s["enemyIds"], s["enemyNames"]):
            if self.seen.setdefault(uid, kind) != kind:
                raise ValueError("identity reuse")
        self.route.observe(s, t)
        self.track.observe(s)
        self.wave.observe(s, t, bool(self.claimed))

    def tick(self, old, s, t):
        self.t = t
        self.observe(s, t)
        event = receipt(observed(old), observed(s), self.seen)
        self.dead.update(event["deaths"])
        # Recurrent environmental exposure: only own previous contact positions.
        if any(
            hp > 0 and kind == "unknown" for u, hp, move, shot, kind, ev, im in event["incoming"]
        ):
            self.danger_sites.append((*xy(s), t))
            self.danger_sites = self.danger_sites[-12:]
        self.f.history.tick(event["dash"], s["dashReady"])
        if event["player_cast"]:
            self.f.last_cast = t
        if event["dealt"]:
            self.f.last_damage = t
        if self.claimed and len(s["items"]) > len(old["items"]):
            self.picked = True
        if self.claimed and s["gold"] > old["gold"]:
            self.gold_seen += s["gold"] - old["gold"]
            self.last_gold = t
        return event

    def objective(self, s, t):
        allobj = list(obj(s))
        gates = [q for q in allobj if q["gate"]]
        rewards = [q for q in allobj if "/MapReward/" in q["name"] and available(q)]
        gear = [q for q in allobj if q["category"] == "DroppedGear" and available(q)]
        doors = [q for q in gates if available(q)]

        def closest(a):
            return min(a, key=lambda q: abs(q["dx"]) + abs(q["dy"]))

        if self.wave.kind == "between":
            return "wave", None
        if self.wave.kind == "quiet":
            if not gates:
                return "waiting", None
            return "explore", waypoint(
                s,
                (sum(g["x"] for g in gates) / len(gates), sum(g["y"] for g in gates) / len(gates)),
            )
        if rewards and self.tries["reward"] < 5:
            return "reward", closest(rewards)
        # A generic DroppedGear also labels a skull. Only the verified equipment source
        # authorizes picking a drop; opening a grave merely enables onward travel.
        if (
            self.claimed == "Chest"
            and gear
            and not self.picked
            and len(s["items"]) < 9
            and self.tries["gear"] < 5
        ):
            match = [o for o in gear if o["name"] == self.gear]
            focus = closest(match or gear)
            self.gear = focus["name"]
            return "gear", focus
        # Wait for physical gear to settle. A chest opening alone is not a pickup.
        if (
            self.claimed == "Chest"
            and not self.picked
            and self.claim_tick is not None
            and t - self.claim_tick < 130
        ):
            return "opening", None
        if (
            self.claimed == "GoldReward"
            and self.claim_tick is not None
            and t - self.claim_tick < 145
            and (not self.gold_seen or t - self.last_gold < 16)
        ):
            return "confirm_gold", None
        if doors and self.wave.confirmed is not None:
            doors = [o for o in doors if t >= self.ignored.get(round(o["x"], 1), -1)] or doors
            aim = closest(doors)
            key = round(aim["x"], 1)
            if not aim["popup"] and abs(aim["dx"]) < 0.55 and abs(aim["dy"]) < 1 and s["grounded"]:
                self.no_prompt[key] += 1
                if self.no_prompt[key] >= 5:
                    self.no_prompt[key] = 0
                    self.ignored[key] = t + 190
                    if len(doors) > 1:
                        aim = closest([x for x in doors if x != aim])
            return "exit", aim
        return "waiting", None

    def mission(self, s, t):
        self.route.sample(s, t)
        if self.wave.kind == "engaged":
            pool = [q for q in entities(s) if q["hp"] > 0 and q["uid"] not in self.dead]
            if pool:
                return self.f.act(s, t, pool, self.route, self.speed)
            return dict(task="occluded", nav="wait", base=0)
        task, o = self.objective(s, t)
        if not o:
            return dict(task=task, nav="wait", base=0)
        ambiguous = task != "gear" and any(
            a["category"] == "DroppedGear" and a["popup"] and available(a) for a in obj(s)
        )
        if ambiguous and o["popup"] and s["grounded"]:
            return dict(task=task, nav="separate_prompts", base=2 if o["dx"] >= 0 else 1, object=o)
        if task in ("reward", "gear", "exit") and o["popup"] and s["grounded"] and not s["blocked"]:
            return dict(
                task=task, nav="interact", base=98 if t - self.last_use >= 12 else 0, object=o
            )
        cmd, nav, path = self.route.guide(s, t, o)
        return dict(task=task, nav=nav, base=cmd, object=o, path=path)

    def defend(self, s, t, plan):
        cmd = plan["base"]
        clip = s["motionClip"]
        alerts = pulse(s, self.speed)
        eta = min([a[2] for a in alerts], default=0)
        impact = False
        for q in entities(s):
            age, wind = potential(q)
            line = (-q["dx"] - 0.067) * q["face"]
            if (
                0 < age <= wind
                and wind - age <= 7
                and abs(q["dy"]) < 1.24
                and -0.6 <= line <= 1.7
                and DB.get(q["kind"], {}).get("action") != "projectile"
            ):
                impact = True
            hazard = PROFILES.get(q["kind"] + "/" + q["clip"])
            if (
                hazard
                and q["age"] > 0
                and abs(q["dx"]) <= hazard["dx"]
                and abs(q["dy"]) <= hazard["dy"]
            ):
                lead = (hazard["progress"] - q["age"]) * hazard["period"]
                if -1 < lead <= 8:
                    impact = True
                if 8 < lead < 31 and cmd in (7, 8):
                    cmd = 2 if cmd == 8 else 1
        if (
            clip == "Dash"
            and (impact or 1 <= eta <= 5)
            and 9 <= cmd <= 11
            and not self.held
            and self.arm != "no_hold"
        ):
            return 0, "hold", eta, impact
        revisit = any(
            45 < t - when < 1300
            and abs(y - s["footY"]) < 1.3
            and 0.45 < (x - s["footX"]) * s["facing"] < 1.6
            for x, y, when in self.danger_sites
        ) and cmd in (1, 2)
        if revisit and clip != "Dash" and s["dashReady"] and s["grounded"]:
            return 6, "revisit", eta, impact
        if (impact or 0 < eta <= 10) and clip != "Dash" and s["dashReady"]:
            return 6, "evade", eta, impact
        if self.arm == "neural_hold" and eta and cmd in CODES and s["orbs"]:
            p, _ = self.track.inputs(s, self.speed)
            rows = entities(s)
            if rows and p[:, 0].any():
                raw = visible(packed(s, rows), self.f.history.last, self.speed)
                obs = pack(
                    raw,
                    raw,
                    [s["dashCd"], self.f.history.window / 24, self.f.history.uses / 2, 0],
                    0,
                    1 if len(rows) > 1 else -1,
                    np.ones(len(rows)),
                )
                z = context(obs, cmd, p)
                if options(p, z)[-1]:
                    vote = int(predict(self.nets["guard"], p, z).argmax())
                    if vote in (2, 3, 4):
                        return {2: 1, 3: 2, 4: 0}[vote], "neural", eta, impact
        return cmd, "save_dash" if cmd != plan["base"] else "none", eta, impact

    def act(self, s, t):
        s = observed(s)
        self.t = t
        d = self.mission(s, t)
        key, why, eta, impact = self.defend(s, t, d)
        resuming = None
        if key != d["base"]:
            self.interrupted = d["task"]
            self.route.cancel(t)
        elif self.interrupted:
            resuming = self.interrupted
            self.interrupted = None
        self.held = why == "hold"
        self.f.history.last = key if key in CODES else 0
        if key == 98:
            task = d["task"]
            self.last_use = t
            self.tries[task] += 1
            if task == "reward":
                self.claimed = d["object"]["category"]
                self.claim_tick = t
        note = self.route.last_report
        self.route.last_report = None
        return d | dict(
            t=t,
            code=key,
            defense=why,
            eta=eta,
            impact=impact,
            return_from=resuming,
            stage=self.wave.kind,
            wave=self.wave.wave,
            zero=self.wave.zero,
            confirmed=self.wave.confirmed,
            landing=note,
            gear=self.gear,
        )
