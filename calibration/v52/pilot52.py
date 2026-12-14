"""NumPy implementation of the observation contract. State lives in stable spawn order."""

from pathlib import Path
import numpy as np
import sys
from common52 import ROOT, OUT

sys.path.extend(
    [
        str(ROOT / "src/skulgym/duel"),
        str(ROOT / "calibration/v41"),
        str(ROOT / "calibration/v51"),
        str(ROOT / "calibration/v511"),
    ]
)
from signals import visible, inference, CODES, expand, sense_real
from online41 import History


def load(name):
    with np.load(name, allow_pickle=False) as z:
        return {k: v.copy() for k, v in z.items()}


def networks(model=None):
    d = dict(
        low=load(ROOT / "reports-v5/model/actor.npz"),
        active=load(ROOT / "reports-v5.1/model/active.npz"),
        defence=load(ROOT / "reports-v5.1.1/model/defence.npz"),
    )
    assert not d["low"]["w0"][:, 72:].any()
    if model:
        d["set"] = load(model)
    return d


def logits(weights, obs, ablate=False):
    x = obs[:80]
    rows = obs[80:].reshape(-1, 28)
    mask = rows[:, 0:1].copy()
    if ablate:
        mask *= rows[:, 27:28]

    def dense(x, name):
        return x @ weights[name + ".weight"].T + weights[name + ".bias"]

    codes = np.tanh(dense(rows[:, :27], "enc.0"))
    codes = np.tanh(dense(codes, "enc.2")) * mask
    focus = (codes * rows[:, 24:25]).sum(0)
    other = codes * (1 - rows[:, 24:25])
    v = np.concatenate((x, focus, other.sum(0), other.max(0)))
    v = np.tanh(dense(v, "body.0"))
    v = np.tanh(dense(v, "body.2"))
    return dense(v, "actor")


def pack(cur, prev, aux, first, other, goals):
    rows = cur[12:].reshape(-1, 12)
    old = prev[12:].reshape(-1, 12)
    obj = []
    for f, r in ((cur, rows), (prev, old)):
        a = r[first]
        b = r[other] if other >= 0 else np.zeros(12, np.float32)
        h = f[:12].copy()
        h[11] = float(any(q[9] and q[3] <= 0.525 for q in (a, b)))
        obj.extend((h, a, b))
    a, b = obj[1:3]
    z = np.array([*aux, a[2] * cur[1] < 0, a[3] < 0.4, a[6] * a[10], b[6] * b[10]], np.float32)
    ix = np.arange(len(rows))
    extra = np.column_stack(
        [
            ix == first,
            goals,
            (old[:, 3] - rows[:, 3]) * 8 * old[:, 0],
            (ix == first) | (ix == other),
        ]
    )
    return np.concatenate(
        (*obj, z, np.column_stack([rows, old, extra]).astype(np.float32).flatten())
    )


class Pilot:
    def __init__(self, nets, arm, ids, n=3):
        if len(set(ids)) != len(ids) or not 1 <= n <= len(ids) <= 32:
            raise ValueError("binding")
        self.ids = list(ids)
        self.n = n
        self.arm = arm
        self.nets = nets
        self.slot = -1
        self.dead = set()
        self.age = 0
        self.h = History()
        self.prev = np.zeros(12 + 12 * len(ids), np.float32)
        self.first = True
        self.vx = 0.0

    def lock(self, raw):
        # A temporary absence is not death. Only an authenticated death
        # permits a forced retarget. Ties keep canonical spawn order.
        if self.slot < 0 or self.slot in self.dead:
            others = [i for i in range(self.n) if i not in self.dead]
            self.slot = min(
                others,
                key=lambda i: abs(raw["objects"][i]["dx"]) if raw["objects"][i] else 1e6,
                default=-1,
            )

    def tick(self, raw, dash, killed):
        self.h.tick(dash, raw["dash_ready"])
        self.dead.update(killed)
        self.lock(raw)

    def act(self, raw, cd):
        self.lock(raw)
        prev = self.slot
        if prev < 0:
            raise RuntimeError("finished")
        f = visible(raw, self.h.last, self.vx)
        ents = f[12:].reshape(-1, 12)
        goal = np.arange(len(ents)) < self.n
        valid = [i for i, q in enumerate(ents) if q[0] and i not in self.dead]

        def rank(i):
            d = abs(raw["objects"][i]["dx"])
            v = ents[i]
            if self.arm == "urgent" and v[6] and v[10]:
                return -10 - float(v[7]) + 0.0001 * d
            return d

        def other(t, goals_only=False):
            return min(
                (k for k in valid if k != t and (not goals_only or goal[k])), key=rank, default=-1
            )

        rem = round(cd * 42)
        aux = [rem / 42, self.h.window / 24, self.h.uses / 2, 0 < rem <= 4]

        def encode(a, b):
            return pack(f, self.prev, aux, a, b, goal)

        if self.arm == "nearest_live" and prev in valid:
            self.slot = min((k for k in valid if goal[k]), key=rank)
        if self.arm in ("active", "defence"):
            from policy51 import decision

            peer = other(prev, True)
            op = decision(
                encode(prev, peer)[:80],
                "active",
                self.nets | dict(margin=0.0),
                self.first,
                self.age,
            )
            if op["swap"]:
                self.slot = peer
            second = prev if op["swap"] else peer
        else:
            second = other(self.slot)
        z = encode(self.slot, second)
        base = inference(self.nets["low"], z[:80])
        scores = base
        if self.arm in ("all", "masked"):
            scores = 0.4 * base + logits(self.nets["set"], z, self.arm == "masked")
        elif self.arm == "defence":
            q = z[:80]
            r = int(inference(self.nets["defence"], q).argmax())
            if (
                r
                and q[72]
                and not (q[2] or q[4] or q[5])
                and q[12]
                and q[24]
                and ((q[18] and q[15] < 0.62) or (q[30] and q[27] < 0.62))
            ):
                scores = np.eye(9)[r - 1]
        elif self.arm not in ("near", "nearest_live", "urgent", "active"):
            raise ValueError(self.arm)
        code = CODES[int(scores.argmax())]
        change = not self.first and prev != self.slot
        self.age = 1 if change else min(4, self.age + 1)
        self.first = False
        self.prev = f
        self.h.last = code
        return dict(
            prior=prev,
            slot=self.slot,
            other=second,
            active=change,
            code=code,
            base=CODES[int(base.argmax())],
            obs=z.tolist(),
        )
