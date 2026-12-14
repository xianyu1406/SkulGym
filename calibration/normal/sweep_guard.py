"""Local CPU inference for a frozen, GPU-trained prediction of strike volumes.
A counterfactual label assumes the enemy motion is unchanged. It is never a
confirmed hit or a reason to override a higher-priority observed hazard.
"""

from functools import lru_cache
import numpy as np
from terrain import axis, entities, side
from sweep_space import History, ACTIONS, ENDS
from forecast import forward
from forecast_guard import load_net


class SweepModel:
    def __init__(self, params, metadata):
        self.meta = metadata
        self.encoder = History()
        self.net = params
        self.eye = np.eye(len(metadata["vocab"]) + 1, dtype=np.float32)
        assert list(ACTIONS) == metadata["actions"] and metadata["ends"] == list(ENDS)

    def predict(self, s, t):
        roster = entities(s)
        rows = self.encoder.encode(s, t, roster)
        if not s["grounded"] or s["motionClip"] in ("Dash", "Skill"):
            return []
        by = {q["uid"]: q for q in roster}
        rows = [r for r in rows if by[r[0]]["maxhp"] >= 250]
        if not rows:
            return []
        features = np.clip(np.asarray([r[1] for r in rows], dtype=np.float32), -3.0, 3.0)
        assert features.shape[1] == self.meta["numeric"]
        x = [features]
        vocab = self.meta["vocab"]
        for j, (lo, hi) in enumerate(self.meta["ranges"]):
            keys = [vocab.get(str(j) + ":" + row[2][j], 0) for row in rows]
            x.append(self.eye[keys, lo:hi])
        values = forward(np.concatenate(x, axis=1), self.net).reshape(
            len(rows), len(ACTIONS), len(ENDS)
        )
        return [
            (by[row[0]], score, bool(k)) for row, score, k in zip(rows, values, keys, strict=True)
        ]


def slot(key, face):
    if key >= 9:
        return 0
    m = key % 3
    relative = 0 if not m else m if face > 0 else 3 - m
    if key >= 6:
        return 6 + int(relative == 2)
    return (3 if key >= 3 else 0) + relative


class SweepGuard:
    def __init__(self, model, apply=False):
        self.nn = model
        self.apply = apply
        self.last = -100
        self.keep = -10
        self.active = False

    @classmethod
    def installed(cls, name, apply):
        w, m = load_net(name)
        return cls(SweepModel(w, m), apply)

    def propose(self, s, t, d, a, prior):
        code, reason, eta, urgent = prior
        if s["blocked"] or d.get("task") != "fight":
            return
        info = self.nn.predict(s, t)
        if (
            s["motionClip"] == "Dash"
            and a.stride.protected
            and t < self.keep
            and code >= 3
            and not urgent
            and self.apply
        ):
            return 0, "preserve_sweep_dash", 0, True
        if not info or code >= 96 or "chant" in d or d.get("linecast"):
            return
        rows = [(q, p) for q, p, known in info if known and q["clip"]]
        if not rows:
            return

        def predict(key):
            v = [p[slot(key, q["face"])] for q, p in rows]
            return np.max(v, axis=0)

        def cost(seq, key):
            first, second, final = seq
            return float(0.44 * final if 6 <= key <= 8 else first + 0.84 * second + 0.34 * final)

        cur = predict(code)
        limit = self.nn.meta["thresholds"]
        if cur[0] < max(0.28, limit[0] * 0.80) and cur[1] < max(0.36, limit[1] * 0.87):
            return
        mark = dict(
            prior=code,
            probabilities=[round(float(v), 4) for v in cur],
            counts=len(rows),
            applied=False,
        )
        d["sweep_model"] = mark
        if urgent or 6 <= code <= 8 or 0 < eta <= 7 or t - self.last < 14:
            return
        if cur[0] < max(0.52, limit[0]) and cur[1] < max(0.61, limit[1]):
            return
        if not a.g.current or a.g.current.kind not in (1, 2):
            return
        q = next((u for u, _ in rows if u["uid"] == d.get("slot")), None)
        x, y = s["footX"], s["footY"]
        options = []

        def consider(key, k, travel, penalty):
            end = x + k * travel
            if k and (s["rays"][side(k)] < travel + 0.3 or not a.g.current.inside(end, -0.27)):
                return
            if a.g.price(end, y, t) > 4:
                return
            forecast = predict(key)
            if key < 6 and (forecast[0] > 0.34 or forecast[1] > 0.43):
                return
            if q and abs(q["dx"]) < 1.5:
                penalty += 0.05 * max(0, abs(q["dx"] - k * travel) - 1.65)
            score = cost(forecast, key) + penalty
            options.append((score, key, forecast))

        if s["dashReady"] and (cur[0] > 0.41 or cur[1] > 0.7):
            k = a.stride.heading or s["facing"]
            consider(6 + axis(k), k, 2.72, 0.21)
        if not s["motionClip"] and cur[0] < 0.43:
            for k in (-1, 0, 1):
                consider(axis(k), k, 1.38, 0.08)
                if s["rays"][4] > 3.1:
                    consider(3 + axis(k), k, 1.49, 0.18)
        if not options:
            return
        score, key, value = min(options, key=lambda q: q[0])
        margin = cost(cur, code) - score
        if margin < 0.25 or key == code:
            return
        mark.update(
            alternative=key, after=[round(float(v), 4) for v in value], margin=round(margin, 4)
        )
        if not self.apply:
            return
        mark["applied"] = True
        self.last = t
        if key >= 6:
            self.keep = t + 13
        return key, "predicted_sweep", 4 if cur[0] > cur[1] else 9, True
