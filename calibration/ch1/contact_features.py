"""Perception for prospective contact on ordinary floors. No route or episode keys."""

import math
import numpy as np
from common54 import entities

LABELS = [
    "Ent",
    "RootEnt",
    "BlossomEnt",
    "ForestKeeper",
    "CarleonRecruit",
    "CarleonManAtArms",
    "CarleonArcher",
    "FlameWizard",
    "GlacialWizard",
    "CarleonAssassin",
]
POSE = ["Attack", "AttackA", "AttackB", "Tackle", "Attack_Ready", "Attack_Melee", "Attack_Ranged"]
N = 4


def bound(v):
    return max(-2.0, min(2.0, v))


def row(s):
    x = s["footX"]
    y = s["footY"] + 0.42
    clip = s["motionClip"] or ""
    r = s["rays"]
    own = [
        s["grounded"],
        s["airJumpCount"],
        s["facing"],
        s["dashReady"],
        s["dashCd"],
        s.get("skill1Ready", False),
        s["vx"] / 8,
        s["vy"] / 24,
        clip == "Dash",
        clip == "Skill",
        clip.startswith("Attack"),
        clip == "JumpAttack",
        min(1.0, s["enemyCount"] / 8),
        min(1.0, len(s["orbs"]) / 8),
    ]
    own.extend(min(1.2, r[i] / 8) for i in (0, 4, 8, 10, 12, 14))
    # Keep the nearest swept distance predictors across actual current shots.
    reports = []
    for b in s["orbs"]:
        if b["src"] == s["playerId"]:
            continue
        dx = b["x"] - x
        dy = b["y"] - y
        vx = b["vx"] - s["vx"] / 60
        vy = b["vy"] - s["vy"] / 60
        time = max(0.0, min(28.0, -(dx * vx + dy * vy) / (vx * vx + vy * vy + 0.00001)))
        crossing = math.hypot(dx + time * vx, dy + time * vy)
        reports.append((crossing + 0.08 * time, dx, dy, time, vx, vy, crossing, b["w"], b["h"]))
    for _, dx, dy, t, vx, vy, p, w, h in sorted(reports)[:2]:
        own.extend(
            [
                1,
                bound(dx / 6),
                bound(dy / 6),
                t / 28,
                bound(vx / 0.3),
                bound(vy / 0.3),
                min(2.0, p / 3),
                min(2.0, w),
                min(2.0, h),
            ]
        )
    own.extend([0] * (38 - len(own)))
    mobs = sorted(
        (q for q in entities(s) if q["maxhp"] >= 1),
        key=lambda q: abs(q["dx"]) + abs(q["dy"]) * 1.75,
    )
    for a in mobs[:N]:
        kind = a["kind"]
        c = a["clip"]
        age = a["age"] if c else 0
        dx, dy = a["dx"], a["dy"]
        risk = [
            1.0,
            bound(dx / 8),
            bound(dy / 5),
            min(2, abs(dx) / 3),
            min(2, abs(dy) / 2),
            a["face"],
            float(-dx * a["face"] > 0),
            bound(a["vx"] / 8),
            bound(a["vy"] / 12),
            bound(a["hp"] / 60),
            a["stun"],
            a["immune"],
            bool(c),
            min(1.5, age),
            float("Attack" in c),
            float("Ready" in c),
            float("Hit" in c),
        ]
        risk += [float(kind == k) for k in LABELS] + [float(c == p) for p in POSE]
        own.extend(risk)
    own.extend([0] * (38 + N * (17 + len(LABELS) + len(POSE)) - len(own)))
    return own


def predict(s, net):
    z = np.asarray(row(s), np.float32)
    for layer in (0, 2, 4):
        z = net[f"{layer}.weight"] @ z + net[f"{layer}.bias"]
        if layer != 4:
            z = np.tanh(z)
    return (1 / (1 + np.exp(-np.clip(z - net["shift"], -30, 30)))).tolist()
