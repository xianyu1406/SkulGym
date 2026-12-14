"""Observable projectile tracking and online NumPy inference. No trial metadata."""

from common53 import *
from pilot52 import Pilot, networks, CODES, load

CAP = 24
WIDTH = 18


def actors(model=False):
    nets = networks(V52 / "model/selected.npz")
    if model:
        nets["guard"] = load(OUT / "model/guard.npz")
    return nets


def arrival(dx, dy, vx, vy, w, h, n=16, pad=0.30):
    for j in range(1, n + 1):
        if abs(dx + j * vx) <= w + pad and -pad <= dy + j * vy <= h + pad:
            return j
    return 0


class Tracker:
    def __init__(self, capacity=CAP):
        self.capacity = capacity
        self.names = {}
        self.old = {}
        self.life = {}
        self.fire = {}
        self.stats = Counter()
        self.history = {}

    def observe(self, s):
        self.names.update(zip(s["enemyIds"], s["enemyNames"]))
        frame = s["frame"]
        for e in s["events"]:
            if e["kind"] == "fire" and self.names.get(e["src"]) == "ForestKeeper":
                k = e["src"], e["shot"]
                if k in self.fire:
                    self.stats["reused"] += 1
                self.fire[k] = frame
        current = {}
        for o in s["orbs"]:
            if self.names.get(o["src"]) != "ForestKeeper":
                continue
            k = o["src"], o["id"]
            if k in current:
                raise ValueError("duplicate projectile instance in sample")
            if o["src"] not in s["enemyIds"]:
                self.stats["owner_missing"] += 1
            xy = (o["x"], o["y"])
            if any(a is None or not math.isfinite(a) for a in xy):
                self.stats["invalid"] += 1
                continue
            generation = self.fire.get(k, -1)
            vx, vy = o.get("vx"), o.get("vy")
            valid = (
                all(a is not None and math.isfinite(a) for a in (vx, vy))
                and abs(vx) + abs(vy) > 1.0e-7
            )
            old = self.old.get(k)
            if not valid:
                self.stats["unknown_velocity"] += 1
                if old and old["birth"] == generation and old["frame"] + 1 == frame:
                    vx, vy = xy[0] - old["x"], xy[1] - old["y"]
                    valid = True
                else:
                    vx = vy = 0.0
            if not (o.get("w") and o.get("h") and o["w"] > 0 and o["h"] > 0):
                self.stats["unknown_box"] += 1
            current[k] = dict(
                x=xy[0], y=xy[1], vx=vx, vy=vy, known=valid, birth=generation, frame=frame
            )
            if k in self.history and k not in self.old and generation == self.history[k]:
                self.stats["reappeared"] += 1
            self.history[k] = generation
        self.stats["disappeared"] += len(set(self.old) - set(current))
        self.stats["peak"] = max(self.stats["peak"], len(current))
        self.old = current
        if len(current) > self.capacity:
            self.stats["overflow"] += 1
            raise OverflowError(
                "projectile capacity; reject trial instead of silently dropping danger"
            )

    def inputs(self, s, speed):
        feet = s["footX"], s["footY"]
        w, h = s["halfWidth"], s["bodyHeight"]
        p = np.zeros((self.capacity, WIDTH), np.float32)
        keys = []
        # Rows are sorted geometrically, never by numerical identity.
        for i, (k, o) in enumerate(
            sorted(
                self.old.items(),
                key=lambda item: (item[1]["x"], item[1]["y"], item[1]["vx"], item[1]["vy"]),
            )
        ):
            dx, dy = o["x"] - feet[0], o["y"] - feet[1]
            vx, vy = o["vx"], o["vy"]
            v = max(-0.30, min(0.30, speed / 60))

            def risk(u):
                return arrival(dx, dy, vx - u, vy, w, h)

            idle, trend, left, right = map(risk, (0, v, -1 / 12, 1 / 12))
            immin = min((z for z in (idle, trend) if z), default=0)
            p[i] = [
                1,
                dx / 4,
                dy / 4,
                vx / 0.15,
                vy / 0.15,
                (vx - v) / 0.30,
                max(-dy, 0, dy - h),
                bool(idle),
                idle / 16,
                bool(trend),
                trend / 16,
                bool(left),
                left / 16,
                bool(right),
                right / 16,
                not left or not right,
                o["known"],
                immin / 16,
            ]
            keys.append([*k, o["birth"], idle, trend, left, right])
        return p, keys


def context(obs, base, p):
    x = np.asarray(obs, np.float32)
    ents = x[80:].reshape(-1, 28)
    flags = ents[:, 0] * ents[:, 6] * ents[:, 10]
    z = np.concatenate(
        [
            x[:12],
            x[72:76],
            np.array(
                [
                    flags.max(),
                    (flags * ents[:, 7]).max(),
                    (flags * (ents[:, 2] > 0)).max(),
                    (flags * (ents[:, 2] < 0)).max(),
                ]
            ),
            np.eye(9)[CODES.index(base)],
        ]
    )
    return z.astype(np.float32)


def options(p, z):
    valid = p[:, 0] > 0
    times = np.rint(p[:, 17] * 16)
    near = valid & (times > 0)
    eta = int(times[near].min()) if near.any() else 0
    active = bool(eta)
    blocked = bool(z[2])
    safe_l = not bool(np.any(p[:, 11] * valid))
    safe_r = not bool(np.any(p[:, 13] * valid))
    usable = bool(z[3]) and not blocked
    return eta, usable, safe_l, safe_r, active


def warn(p, z):
    eta, dash, l, r, active = options(p, z)
    if not active:
        return 0
    if dash and eta <= 10:
        return 1
    if z[2]:
        return 0
    if z[17] >= 0.78 and eta > 7:
        return 0
    if l != r:
        return 2 if l else 3
    if l and r and eta <= 8:
        valid = p[:, 17] > 0
        return 2 if p[valid, 3].sum() > 0 else 3
    return 0


def predict(net, p, z):
    def linear(x, k):
        return x @ net[k + ".weight"].T + net[k + ".bias"]

    enc = np.tanh(linear(np.tanh(linear(p, "proj.0")), "proj.2")) * p[:, :1]
    a = np.concatenate([enc.sum(0), enc.max(0), z])
    a = np.tanh(linear(a, "body.0"))
    a = np.tanh(linear(a, "body.2"))
    return linear(a, "head")


def combine(choice, base, z):
    if choice == 0 or z[2]:
        return base
    if choice == 1:
        return 6 if z[3] else base
    return (0, 6, 1, 2, 0)[choice]


class Driver:
    def __init__(self, nets, arm, ids):
        self.arm = arm
        self.core = Pilot(
            nets,
            {"rule": "urgent", "neural": "all", "masked": "all", "all_rule": "all"}.get(arm, arm),
            ids,
        )
        self.nets = nets
        self.tracker = Tracker()

    def act(self, s, raw):
        d = self.core.act(raw, s["dashCd"])
        p, watch = self.tracker.inputs(s, self.core.vx)
        base = d["code"]
        z = context(d["obs"], base, p)
        eta, ready, left, right, active = options(p, z)
        choice = 0
        if self.arm in ("rule", "all_rule"):
            choice = warn(p, z)
        elif self.arm in ("neural", "masked"):
            # Mask the whole observation channel including its activation gate.
            input_rows = p if self.arm == "neural" else np.zeros_like(p)
            if options(input_rows, z)[-1]:
                choice = int(predict(self.nets["guard"], input_rows, z).argmax())
        key = combine(choice, base, z)
        self.core.h.last = key
        return d | dict(
            original=base,
            code=key,
            eta=eta,
            changed=key != base,
            choice=choice,
            safe_left=left,
            safe_right=right,
            watch=watch,
        )
