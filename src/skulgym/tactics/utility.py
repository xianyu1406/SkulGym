"""A single implementation of the visible feature contract for NumPy and Torch.
All columns are current or historical. Object identity is an external index only.
"""

from pathlib import Path
import numpy as np
import json

ROOT = Path(__file__).resolve().parents[3]
CONFIG = json.loads((ROOT / "configs/v5.4/utility.json").read_text(encoding="utf8"))
NAMES = CONFIG["mode_fields"]
TYPES = {"Ent": 1, "CarleonRecruit": 2, "CarleonArcher": 3, "ForestKeeper": 4}
SIGNS = (1, 1, 1, 1, 1, -1, -1, -1, -1)


def manual():
    c = CONFIG
    w = np.array(c["weights"], dtype=np.float32)
    return np.array(
        [*(w / w.sum()), c["scales"]["arrival"], c["hysteresis"], c["minimum_hold"], *c["priors"]],
        np.float32,
    )


def score(rows, player, incumbent, theta, xp=np, mode="utility"):
    """rows[B,K,14] = dx,dy,hp,face,wind age,wind duration,half,family,
    graph eta (negative for flat), path risk, valid, fallback prior, velocity,confidence.
    player[B,4] = facing, observable cooldown, recovery estimate, combo flag.
    """
    f = CONFIG["scales"]

    def clip(x):
        return xp.clip(x, 0, 1)

    dx, dy, hp, face, age, wind, half, tag, route, detour, valid, fallback, vx, confidence = [
        rows[:, :, i] for i in range(14)
    ]
    facing, cd, lag, combo = [player[:, i, None] for i in range(4)]
    distance = xp.abs(dx)
    turn = (dx * facing < 0) * 1.0
    ranged = (tag == 3) | (tag == 4)
    prior = xp.where(
        tag == 2,
        theta[:, 12, None],
        xp.where(tag == 3, theta[:, 13, None], xp.where(tag == 4, theta[:, 14, None], fallback)),
    )
    front = 1.204 + half
    flat = xp.clip((distance - front) / f["walking"], 0, 500)
    flat = xp.clip(flat - xp.where((cd == 0) & (flat > 28), f["dash_saving"], 0.0), 0, 500)
    # Predict at most 12 frames of the observed pursuit velocity.
    drift = xp.clip(vx * xp.sign(dx), -0.05, 0.05) * xp.clip(flat, 0, 12) / f["walking"]
    eta = xp.where(route >= 0, route, xp.clip(flat + drift, 0, 500)) + lag + turn * f["turn"]
    if mode == "linear":
        eta = (dx**2 + dy**2) ** 0.5 / f["walking"]
    line = ((-dx - 0.067) * face >= -0.60) & ((-dx - 0.067) * face <= 1.7) & (xp.abs(dy) < 1.5)
    # Only wind-up that can still be interrupted yields a cancel opportunity.
    casting = (age > 0) & (age <= wind)
    slack = wind - age - eta - f["entry"]
    can = casting & (slack >= 0)
    tempo = xp.where(casting, clip(1 - (wind - age) / f["hazard"]), 0.12 * clip(1 - distance / 6))
    exposure = xp.where(ranged, 0.87, xp.where(line, 1.0, 0.18))
    threat = tempo * exposure * xp.where(casting & ~can, 0.15, 1.0) * clip(1 - eta / 96)
    cancel = can * exposure * clip(1 - slack / 48)
    finish = clip((15 - hp) / 10) * clip(1 - eta / 60)
    spacing = xp.abs(dx[:, :, None] - dx[:, None, :])
    multi = clip(
        (
            (
                (spacing <= 2.65)
                & (xp.abs(dy[:, :, None] - dy[:, None, :]) < 1.1)
                & (valid[:, None, :] > 0)
            )
            * 1.0
        ).sum(2)
        * 0.5
        - 0.5
    )
    # Kill cost starts only after arrival at attack range.
    kill = clip((f["entry"] + xp.clip(hp / f["base_hit"] - 1, 0, 30) * f["interval"]) / f["lethal"])
    between = (
        (dx[:, :, None] * dx[:, None, :] > 0)
        & (distance[:, None, :] + 0.3 < distance[:, :, None])
        & (valid[:, None, :] > 0)
    )
    exposure_count = (between * (0.14 + 0.23 * tempo[:, None, :])).sum(2)
    sides = (((dx > 0) & (valid > 0)).any(1) & ((dx < 0) & (valid > 0)).any(1))[:, None]
    risk = clip(
        detour
        + exposure_count
        + 0.11 * sides
        + 0.17 * (cd > 0) * clip(eta / 30)
        + 0.07 * (flat > 24)
        + (1 - confidence) * f["unknown_risk"]
    )
    if mode in ("linear", "eta"):
        risk = risk * 0
    changing = (~incumbent) & incumbent.any(1)[:, None]
    switch = changing * (0.27 + 0.33 * turn + 0.4 * combo)
    path = clip(eta / theta[:, 9, None])
    features = xp.stack([prior, threat, cancel, finish, multi, path, kill, risk, switch], 2)
    unsigned = features * theta[:, None, :9]
    value = unsigned[:, :, :5].sum(2) - unsigned[:, :, 5:].sum(2)
    return xp.where(valid > 0, value, -1e4), features, eta, threat + cancel


def choose_np(rows, player, slot, age, theta, mode, force=False):
    limit = len(rows)
    current = np.arange(limit) == slot
    u, f, eta, th = score(rows[None], player[None], current[None], theta[None], mode=mode)
    v = u[0]
    ok = rows[:, 10] > 0
    if not ok.any():
        return -1, v, f[0], eta[0], "no_route"
    near = np.abs(rows[:, 0]) + np.abs(rows[:, 1]) * 0.9
    if mode in ("near", "nearest_live", "ranged"):
        cost = near - (100.0 * np.isin(rows[:, 7], (3, 4)) if mode == "ranged" else 0.0)
        chosen = int(np.argmin(np.where(ok, cost, 1e6)))
        if slot >= 0 and ok[slot] and mode == "near" and not force:
            chosen = slot
        reason = mode
    else:
        chosen = int(np.argmax(v))
        reason = "best"
        if slot >= 0 and ok[slot] and not force and chosen != slot:
            urgent = th[0, chosen] >= CONFIG["danger_override"]
            if not urgent and (age < theta[11] or v[chosen] - v[slot] < theta[10]):
                chosen = slot
                reason = "hysteresis"
    return chosen, v, f[0], eta[0], reason
