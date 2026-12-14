"""Merge the trained short-horizon warnings and physical execution gates."""

from pathlib import Path
import json, hashlib
import numpy as np
from forecast import Predictor
from terrain import side, entities, axis, sign
from timing_guard import preserve
from functools import lru_cache


@lru_cache(maxsize=2)
def load_net(name):
    p = Path(__file__).resolve().parents[2] / "configs/normal" / name
    info = json.loads(p.with_suffix(".json").read_text(encoding="utf8"))
    w = p.with_suffix(".npz")
    assert hashlib.sha256(w.read_bytes()).hexdigest() == info["best"]["sha"]
    with np.load(w, allow_pickle=False) as r:
        weights = dict(r)
    return weights, info


class Alert:
    def __init__(self, name):
        self.nn = Predictor(*load_net(name))
        self.until = -99
        self.triggered = {}
        self.air_until = -1

    def choose(self, s, t, d, a, base):
        if d["task"] != "fight" or s["blocked"]:
            return base
        actors = entities(s)
        probs = self.nn.predict(s, t, actors)
        if not probs:
            return base
        u = max(probs, key=lambda v: v[1][1] + v[1][0] * 0.4 + v[1][2] * 0.11)
        p4, p10, p22 = u[1]
        uid = u[0]
        short, soon, long = self.nn.info["thresholds"]
        near = sum(z[1][1] >= soon for z in probs)
        if max(p4, p10, p22) > 0.13:
            d["contact_net"] = dict(
                actor=uid, p=[round(z, 4) for z in u[1]], multiple=near, base=base[0]
            )
        now = a.stride.protected
        code, reason, eta, impact = base
        if s["motionClip"] == "Dash" and now:
            if t < self.air_until and code >= 3 and not impact:
                return 0, "protect_air_contact", 0, True
            held = preserve(s, t, d, a, base, p4 > 0.21 or p10 > soon or t < self.until)
            return held
        if (
            not s["grounded"]
            and s["dashReady"]
            and not now
            and (not impact or reason == "keep_landing")
            and not s["motionClip"]
            and reason in ("keep_landing", "recover_footing", "none")
            and code < 3
            and (p4 >= short or (p4 > 0.22 and p10 > 0.56 and near >= 2))
            and t - self.triggered.get(uid, -99) > 24
            and t - a.stride.in_contact.get(uid, -99) > 12
        ):
            # The dash flattens vertical velocity. Substitute it for landing
            # only when the platform really continues under the resulting endpoint.
            k = a.stride.heading or s["facing"]
            x, y = s["footX"], s["footY"]
            span = min(2.65, s["rays"][side(k)] - 0.31)
            end = x + k * span
            support = [
                m
                for m in a.g.nodes
                if m.kind in (1, 2)
                and -0.06 < y - m.y < 2.8
                and m.inside(end, -0.33)
                and m.inside(x, -0.1)
                and a.g.price(end, m.y, t) < 1.55
            ]
            keepoff = any(
                m.kind == 4 and m.dx(end) < 1.34 and abs(m.y - y) < 3.1 for m in a.g.nodes
            )
            if span > 0.69 and support and not keepoff:
                self.triggered[uid] = t
                self.air_until = t + 13
                self.until = self.air_until
                return 6 + axis(k), "forecast_air", 4, True
        if (
            not s["grounded"]
            or not a.g.current
            or s["motionClip"] in ("Skill", "Dash")
            or impact
            or reason not in ("none", "conserve", "hold")
            or now
        ):
            return base
        # Never claim an evasion without an actual input. The old actor and
        # the cancel/edge safety systems retain priority over learned risk.
        if (p10 > soon or p22 > long + 0.14) and 12 <= code <= 14:
            q = next(q for q in actors if q["uid"] == uid)
            dx = q["dx"]
            base = (
                9 if abs(dx) < 1.48 and dx * s["facing"] > -0.17 else axis(dx),
                "forecast_reserve",
                eta,
                False,
            )
        if p4 < short and p10 < max(0.61, soon):
            return base
        if t - self.triggered.get(uid, -99) < 22 or t - a.stride.in_contact.get(uid, -99) < 12:
            return base
        if not s["dashReady"] or s["motionClip"] not in ("", "AttackA", "AttackB", "Walk", "Run"):
            return base
        k = a.stride.heading or s["facing"]
        p = a.g.current
        x = s["footX"]
        y = s["footY"]
        span = min(2.75, max(0, s["rays"][side(k)] - 0.34))
        if not p.kind in (1, 2) or span < 0.45 or not p.inside(x + k * span, -0.23):
            return base
        if max(a.g.price(x + k * span * f, y, t) for f in (0.5, 1)) > 1.85:
            return base
        if any(n.kind == 4 and n.dx(x + k * span) < 1.4 and abs(n.y - y) < 1.4 for n in a.g.nodes):
            return base
        self.triggered[uid] = t
        self.until = t + 12
        return 6 + axis(k), "forecast_guard", 4 if p4 >= short else 8, True
