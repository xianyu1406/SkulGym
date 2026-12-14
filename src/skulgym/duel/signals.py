"""Contract shared by real NumPy inference and GPU rollout. No episode metadata."""

import numpy as np

CODES = (0, 1, 2, 9, 10, 11, 6, 7, 8)
LABELS = (
    "idle",
    "left",
    "right",
    "attack",
    "left_attack",
    "right_attack",
    "dash",
    "left_dash",
    "right_dash",
)
FEATURES = (
    "hp",
    "face",
    "dash",
    "dash_ready",
    "attack_a",
    "attack_b",
    "clip_progress",
    "vx",
    "past_direction",
    "past_attack",
    "past_dash",
    "urgent",
    *tuple(
        f"{role}_{field}"
        for role in ("target", "other")
        for field in (
            "present",
            "hp",
            "dx",
            "abs_dx",
            "face",
            "hit",
            "wind",
            "phase",
            "near",
            "now",
            "line",
            "reach",
        )
    ),
)
WIDTH = len(FEATURES)


def expand(key, repeat):
    if key not in CODES:
        raise ValueError(key)
    return [key] + [0 if key >= 6 and key <= 8 else key % 3] * (repeat - 1)


def visible(raw, last=-1, vx=0, mask=False):
    """Transform only present and past signals. Enemy animation is visible normalized progress."""
    mode = raw["mode"]
    phase = raw["progress"]
    result = [
        raw["hp"] / 100,
        raw["face"],
        mode == "Dash",
        raw["dash_ready"],
        mode == "AttackA",
        mode == "AttackB",
        phase,
        min(1, max(-1, vx / 5)),
        (0, -1, 1)[last % 3] if last >= 0 else 0,
        last >= 9,
        6 <= last <= 8,
        0.0,
    ]
    for enemy in raw["objects"]:
        if not enemy:
            result.extend([0.0] * 12)
            continue
        dx = enemy["dx"]
        wind = (
            not mask
            and enemy["action"] == "Attack"
            and enemy["progress"] is not None
            and 0 < enemy["progress"] < 45.5 / 105
        )
        age = round(enemy["progress"] * 105) if wind else 0
        now = wind and age >= 42
        line = -0.6 <= (-dx - 0.067) * enemy["face"] <= 1.7
        result.extend(
            [
                1,
                enemy["hp"] / 41,
                np.clip(dx / 4, -2, 2),
                min(2, abs(dx / 4)),
                enemy["face"],
                enemy["action"].startswith("Hit") and not mask,
                wind,
                age / 45,
                wind and age >= 34,
                now,
                line if not mask else 0,
                -1.486 <= dx * raw["face"] <= 1.955,
            ]
        )
        if now and abs(dx) <= 2.1:
            result[11] = 1.0
    return np.array(result, dtype=np.float32)


def sense_real(s, ids):
    obs = []
    for key in ids:
        if key not in s["enemyIds"]:
            obs.append(None)
            continue
        k = s["enemyIds"].index(key)
        ent = s["enemies"][13 * k : 13 * k + 13]
        if s["enemyNames"][k] != "Ent" or ent[4] <= 0:
            obs.append(None)
            continue
        obs.append(
            dict(
                dx=ent[0],
                dy=ent[1],
                hp=ent[4],
                face=ent[6],
                action=s["enemyMotionClips"][k],
                progress=ent[10],
            )
        )
    action = s["motionClip"] or s["actionType"] or ""
    return dict(
        hp=s["hp"],
        face=s["facing"],
        mode=action,
        progress=float(s["motionTime"] or 0),
        dash_ready=bool(s["dashReady"]),
        objects=obs,
    )


def rule(x, defense=True):
    # Hold position through a predicted contact. The attack's heading is locked.
    dx = x[14] * 4
    risks = []
    for k in (12, 24):
        if x[k] and x[k + 6]:
            t = 46 - round(x[k + 7] * 45)
            ahead = -x[k + 2] * 4 * x[k + 4]
            if -0.65 <= ahead <= 1.80:
                risks.append(t)
    if defense and risks:
        wait = min(risks)
        if wait <= 4 and x[3] and not x[2]:
            return 6
        if wait <= 10:
            return 0
    if x[2] and x[6] < 0.17:
        return 0
    if dx * x[1] < 0 and abs(dx) > 0.55:
        return 2 if dx > 0 else 1
    if abs(dx) > 1.57:
        return 2 if dx > 0 else 1
    return 9


def inference(weights, x):
    inputs = np.asarray(x, np.float32)
    for i in range(3):
        inputs = inputs @ weights[f"w{i}"].T + weights[f"b{i}"]
        if i < 2:
            inputs = np.tanh(inputs)
    return inputs


def action(name, obs, legacy, actor, first):
    if name == "distance":
        dx = legacy[0] * 4
        key = (
            (2 if dx > 0 else 1)
            if (abs(dx) > 1.95 or (dx * legacy[6] < 0 and abs(dx) > 0.35))
            else 9
        )
        return key, []
    if name == "guard":
        return rule(obs[:WIDTH]), []
    logits = inference(first, legacy) if name == "v1" else inference(actor, obs)
    idx = int(logits.argmax())
    key = CODES[idx]
    if name == "no_dash" and key in (6, 7, 8):
        key = 0
    return key, logits.tolist()
