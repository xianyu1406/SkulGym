"""Causal features for an imminent-contact model.
All coordinates are distances to the current player. Instance and attack
names are used for events and learned categories only. No allocator variables.
"""

import math
import numpy as np

HEADS = (4, 10, 22)


def select_actor(a):
    return bool(
        a["hp"] >= 1
        and not (a["maxhp"] == 3000 and a["kind"] == "Unspecified")
        and abs(a["dx"]) <= 16.5
        and abs(a["dy"]) <= 7.6
    )


def categories(a):
    return a["kind"], a["clip"] or "", a["kind"] + "/" + (a["clip"] or "")


def descriptor(s, q, prior):
    dx = q["dx"]
    dy = q["dy"]
    dx0, dy0, age0, clip0, delta = prior
    vx = (dx - dx0) / max(delta, 1)
    vy = (dy - dy0) / max(delta, 1)
    clip = q["clip"] or ""
    age = q["age"] or 0.0
    face = q["face"]
    rate = (age - age0) / max(1, delta) if clip0 == clip and age >= age0 else 0.0
    to = dx * face
    speed = s["vx"] / 60.0
    forecast = dy + (q["vy"] - s["vy"]) * 8 / 60.0 + (0 if s["grounded"] else 0.40)
    move = s["motionClip"] or ""
    v = [
        min(2.0, abs(dx) / 7.0),
        min(1.0, abs(dx) * 0.48),
        dx * face / 7.0,
        (dx * s["facing"] > 0),
        dy / 4.0,
        abs(dy) / 3.0,
        min(1.0, abs(dy)),
        q["width"] / 2.0,
        q["height"] / 2.0,
        q["vx"] * face * 0.085,
        q["vy"] * 0.045,
        speed * face * 6.0,
        s["vy"] * 0.06,
        vx * face * 5.0,
        vy * 5.0,
        abs(dx + vx * 7) / 5.0,
        abs(forecast) * 0.5,
        math.log1p(q["maxhp"]) / 8,
        min(1.0, q["hp"] / max(1, q["maxhp"])),
        q["stun"],
        q["immune"],
        min(2, age),
        min(1, rate * 55),
        min(1, age / max(0.00001, rate) / 120.0) if rate else 0.0,
        bool(clip),
        ("Attack" in clip),
        ("Ready" in clip),
        ("Dash" in clip or "Tackle" in clip),
        ("Hit" in clip),
        ("Idle" in clip or "Walk" in clip),
        ("Cast" in clip or "Explosion" in clip),
        s["grounded"],
        bool(s["airJumpCount"]),
        s["facing"] == face,
        min(1, s["rays"][0 if dx > 0 else 8] / 8),
        s["rays"][0 if dx > 0 else 8] < abs(dx) - 0.3,
        min(1, s["rays"][4] / 6),
        min(1, s["rays"][12] / 6),
        move == "Dash",
        "Attack" in move,
        move == "Skill",
        (s["dashReady"]),
        min(1.0, s["dashCd"]),
        float(s["motionTime"] or 0.0) if move else 0.0,
    ]
    # A constant-velocity closest approach to the current player over 22 frames.
    closest = 3.0
    flight = 1.0
    toward = 0.0
    near = 1.0
    for p in s["orbs"]:
        if p["src"] != q["uid"]:
            continue
        x = p["x"] - s["footX"]
        y = p["y"] - s["footY"] - 0.5
        u = p["vx"] - speed
        w = p["vy"] - (s["vy"] / 60.0)
        dot = -x * u - y * w
        f = min(22.0, max(0.0, dot / max(0.0001, u * u + w * w)))
        r = math.hypot(x + f * u, y + f * w)
        near = min(near, math.hypot(x, y) / 8)
        if r < closest:
            closest = r
            flight = f / 22
            toward = dot > 0
    return v + [closest / 3, flight, toward, near]


class Context:
    def __init__(self):
        self.prior = {}
        self.stamp = -1
        self.rows = None

    def encode(self, s, t, pool):
        if self.stamp == t:
            return self.rows
        out = []
        current = {}
        for q in pool:
            if not select_actor(q):
                continue
            uid = q["uid"]
            entry = (q["dx"], q["dy"], q["age"] or 0.0, q["clip"] or "", t)
            last = self.prior.get(uid, entry)
            gap = t - last[-1]
            if gap <= 0 or gap > 12:
                last = entry
                gap = 1
            current[uid] = entry
            out.append((uid, descriptor(s, q, (*last[:-1], gap)), categories(q)))
        self.stamp = t
        self.rows = out
        self.prior = current
        return out


def forward(x, weights):
    for i in range(3):
        x = x @ weights["w" + str(i)] + weights["b" + str(i)]
        if i < 2:
            x = np.maximum(x, 0.0)
    return 1 / (1 + np.exp(-np.clip(x, -25, 25)))


class Predictor:
    def __init__(self, net, meta):
        self.weights = net
        self.info = meta
        self.eye = np.eye(len(meta["vocab"]) + 1, dtype=np.float32)
        self.encoder = Context()

    def predict(self, s, t, pool):
        rows = self.encoder.encode(s, t, pool)
        if not rows:
            return []
        desc = np.clip(np.array([v for _, v, _ in rows], dtype=np.float32), -3.0, 3.0)
        vocab = self.info["vocab"]
        blocks = [desc]
        for k in range(3):
            idx = [vocab.get(str(k) + ":" + c[k], 0) for _, _, c in rows]
            lo, hi = self.info["ranges"][k]
            blocks.append(self.eye[idx, lo:hi])
        arr = np.concatenate(blocks, axis=1)
        scores = forward(arr, self.weights)
        return [(row[0], p.tolist()) for row, p in zip(rows, scores, strict=True)]
