"""Shared contract, importable by the isolated NumPy client without PyTorch."""

import math
from dataclasses import dataclass

import numpy as np

ACTIONS = (0, 1, 2, 9, 10, 11)
NAMES = ("idle", "left", "right", "attack", "left_attack", "right_attack")
OUTCOMES = (
    "running",
    "success",
    "trade",
    "hurt_first",
    "wrong_target",
    "timeout",
    "abort",
    "technical",
)
FEATURES = (
    "target_dx/4",
    "abs_target_dx/4",
    "target_dy/2",
    "present",
    "vx/5",
    "vx_valid",
    "facing",
    "grounded",
    *(f"previous_{a}" for a in NAMES),
)
LIMIT = 96
REPEAT = 4


def expand(code, repeat=REPEAT):
    if code not in ACTIONS:
        raise ValueError("first-hit action outside restricted set")
    return [code] + [code % 3] * (repeat - 1)


def row(s, key):
    if key is None:
        return None
    ids = s.get("enemyIds", [])
    if ids.count(key) != 1:
        return None
    slot = ids.index(key)
    side = s.get("enemyNames", [])
    e = s.get("enemies", [])[13 * slot : 13 * slot + 13]
    if (
        len(e) != 13
        or slot >= len(side)
        or not all(math.isfinite(v) for v in (e[0], e[1], e[4]))
        or e[4] <= 0
    ):
        return None
    return side[slot], e[0], e[1], e[4]


@dataclass(frozen=True)
class Binding:
    scene: str
    ids: tuple
    names: tuple

    @classmethod
    def bind(cls, s, scene="auto", targets=None):
        if scene == "auto":
            scene = {"05(Clone)": "ent", "29(Clone)": "archer", "Entry(Clone)": "entry"}.get(
                s.get("map"), "mixed"
            )
        if scene not in ("entry", "archer", "ent", "mixed", "first"):
            raise ValueError(scene)
        wanted = {"archer": "CarleonArcher", "ent": "Ent", "first": "Ent"}.get(scene)
        cap = {"entry": 0, "ent": 2, "archer": 1, "first": 1, "mixed": 2}[scene]
        if targets is None:
            items = []
            for key in s.get("enemyIds", []):
                r = row(s, key)
                if r and (not wanted or r[0] == wanted):
                    items.append((r[1] ** 2 + r[2] ** 2, key, r[0]))
            items.sort()
            items = items[:cap]
            return cls(scene, tuple(v[1] for v in items), tuple(v[2] for v in items))
        ids = tuple(targets)[:2]
        return cls(scene, ids, tuple((row(s, k) or ("",))[0] for k in ids))

    def get(self, s, i=0):
        if i >= len(self.ids):
            return None
        r = row(s, self.ids[i])
        return r if r and r[0] == self.names[i] else None


def live_features(s, binding, vx, valid, prev):
    obj = binding.get(s)
    dx, dy = obj[1:3] if obj else (0.0, 0.0)
    return np.array(
        [
            dx / 4,
            abs(dx) / 4,
            dy / 2,
            float(obj is not None),
            vx / 5 if valid else 0.0,
            float(valid),
            s["facing"],
            float(s["grounded"]),
            *(float(prev == a) for a in ACTIONS),
        ],
        np.float32,
    )


class LiveWindow:
    """O(1) online history. One initial observation, one tick update per gate."""

    def __init__(self, s, binding=None):
        self.binding = binding or Binding.bind(s, "first")
        self.prev = -1
        self.vx = 0.0
        self.valid = False
        self.state = s
        self.begin()

    def begin(self):
        self.clock = 0.0
        self.start = self.state
        self.ok = True

    def advance(self, s):
        dt = s.get("dt")
        self.ok = (
            self.ok
            and dt is not None
            and math.isfinite(dt)
            and dt >= 0
            and s["frame"] == self.state["frame"] + 1
            and s["room"] == self.state["room"]
        )
        if self.ok:
            self.clock += dt
        self.state = s

    def finish(self, code):
        self.prev = code
        self.valid = bool(
            self.ok
            and self.clock > 0
            and self.start.get("hasCollider")
            and self.state.get("hasCollider")
        )
        self.vx = (self.state["footX"] - self.start["footX"]) / self.clock if self.valid else 0.0
        self.begin()

    def obs(self):
        return live_features(self.state, self.binding, self.vx, self.valid, self.prev)


def judge(previous, s, binding):
    """Pair health callbacks with pre-hit HP. A mere hitbox/attack event never scores."""
    me = s["playerId"]
    locked = binding.ids[0]
    pre = {}
    hit = other = False
    hurt = s["hp"] < previous["hp"]
    damage = 0.0
    for e in s["events"]:
        chain = e["src"], e["dst"], e["move"], e["shot"]
        if e["kind"] == "prehp":
            pre[chain] = e["hp"]
        if e["kind"] != "health":
            continue
        before = pre.pop(chain, None)
        if before is None or before <= e["hp"] or e["amount"] <= 0:
            continue
        if e["dst"] == me:
            hurt = True
        if (
            e["src"] != me
            or e["key"] != "Melee"
            or e["tag"] != "Basic"
            or e["clip"] not in ("AttackA", "AttackB")
        ):
            continue
        if e["dst"] == locked:
            hit = True
            damage += before - e["hp"]
        else:
            other = True
    result = 2 if hit and hurt else 1 if hit else 3 if hurt else 4 if other else 0
    return result, dict(target_hit=hit, other_hit=other, hurt=hurt, target_loss=damage)


def numpy_policy(w, obs):
    x = np.asarray(obs, dtype=np.float32)
    for i in range(3):
        x = x @ w[f"w{i}"].T + w[f"b{i}"]
        if i < 2:
            x = np.tanh(x)
    return x


def controller(name, x, decision, rng, settings, weights=None):
    if name == "uniform":
        logits = np.zeros(6, np.float32)
        idx = int(rng.integers(6))
    elif name == "fixed":
        delay = settings["walk_decisions"]
        code = 2 if decision < delay else 9 if (decision - delay) % 6 == 0 else 0
        idx = ACTIONS.index(code)
        logits = np.eye(6, dtype=np.float32)[idx]
    elif name == "rule":
        dx = x[0] * 4
        code = (
            0
            if not x[3]
            else (2 if dx > 0 else 1)
            if (abs(dx) > settings["reach"] or (dx * x[6] < 0 and abs(dx) > 0.35))
            else 9
        )
        idx = ACTIONS.index(code)
        logits = np.eye(6, dtype=np.float32)[idx]
    elif name == "ppo":
        logits = numpy_policy(weights, x)
        idx = int(np.argmax(logits))
    else:
        raise ValueError(name)
    return ACTIONS[idx], logits.tolist()
