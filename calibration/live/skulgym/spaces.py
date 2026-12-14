"""Stable Gymnasium arrays. Unabridged identities and values stay in info['state']."""

from __future__ import annotations

import zlib
from typing import Any

import gymnasium as gym
import numpy as np
from numpy.typing import NDArray

from .config import CAPS

type State = dict[str, Any]
type Observation = dict[str, NDArray[np.float32]]
type Action = NDArray[np.int64]
BUTTONS = (
    "left",
    "right",
    "up",
    "down",
    "jump",
    "dash",
    "attack",
    "skill1",
    "skill2",
    "swap",
    "essence",
    "interact",
    "submit",
    "cancel",
    "inventory",
    "ui1",
    "ui2",
    "ui3",
)
ACTION_DIMS = (3, 3) + (2,) * 14


def buttons(*keys: str) -> Action:
    """Combine non-conflicting controls, e.g. buttons('right', 'jump', 'attack')."""
    pressed = set(keys)
    if unknown := pressed.difference(BUTTONS):
        raise ValueError(f"Unknown buttons: {sorted(unknown)}")
    if {"left", "right"} <= pressed or {"up", "down"} <= pressed:
        raise ValueError("Opposite directions cannot be held simultaneously")
    return np.asarray(
        [
            int("left" in pressed) + 2 * int("right" in pressed),
            int("up" in pressed) + 2 * int("down" in pressed),
            *(int(k in pressed) for k in BUTTONS[4:]),
        ],
        dtype=np.int64,
    )


def button_mask(action: Action) -> int:
    a = np.asarray(action)
    if a.shape != (16,) or a.dtype.kind not in "iu" or np.any(a < 0) or np.any(a >= ACTION_DIMS):
        raise ValueError(
            "Expected MultiDiscrete([3,3]+[2]*14). Use buttons(...) to build an action."
        )
    return int(a[0]) | (int(a[1]) << 2) | sum(int(v) << i for i, v in enumerate(a[2:], 4))


# Scales are feature units, not hard limits. A separate presence column indicates padding.
PLAYER = {
    "x": 50,
    "y": 30,
    "vx": 15,
    "vy": 20,
    "hp": 200,
    "maxHp": 200,
    "shield": 100,
    "facing": 1,
    "grounded": 1,
    "blocked": 1,
    "dialogue": 1,
    "combat": 1,
    "swapReady": 1,
    "swapCd": 1,
    "dashReady": 1,
    "dashCd": 1,
    "skill1Ready": 1,
    "skill1Cd": 1,
    "skill2Ready": 1,
    "skill2Cd": 1,
    "hasEssence": 1,
    "essenceCd": 1,
    "motionTime": 1,
    "revives": 2,
}
PROGRESS = {
    "difficulty": 10,
    "rookie": 1,
    "clearedLevel": 10,
    "stage": 4,
    "path": 12,
    "node": 2,
    "room": 60,
    "gold": 5000,
    "bones": 100,
    "quartz": 100,
    "kills": 200,
    "bossKills": 8,
    "cleared": 1,
    "enemyCount": 24,
    "projectileCount": 32,
    "objectCount": 24,
    "frame": 54000,
}
ENTITY_SPEC = {
    "enemies": (
        24,
        (20, 15, 15, 20, 500, 500, 1, 4, 4, 4, 1, 1, 1),
        ("enemyNames", "enemyMotions"),
    ),
    "objects": (24, (20, 15, 1, 1, 1, 1), ("objectNames",)),
    "projectiles": (32, (20, 15, 20, 20, 3, 50), ()),
}
EQUIPMENT = ("skull", "nextSkull", "skill1", "skill2", "essence", "motion")


def identity(name: str) -> float:
    """Stable category code. No dependence on Python's per-process hash salt."""
    return ((zlib.crc32(name.encode()) & 0xFFFFFF) + 1) / 16777216 if name else 0.0


def shapes() -> dict[str, tuple[int, ...]]:
    return {
        "player": (len(PLAYER),),
        "progress": (len(PROGRESS) + 8,),
        "traits": (12,),
        "hidden": (11,),
        "rays": (16,),
        "equipment": (len(EQUIPMENT) + 9 + 4,),
        **{
            key: (limit, 1 + len(units) + len(names))
            for key, (limit, units, names) in ENTITY_SPEC.items()
        },
    }


def observation_space() -> gym.spaces.Dict:
    return gym.spaces.Dict(
        {
            key: gym.spaces.Box(-1000, 1000, shape=shape, dtype=np.float32)
            for key, shape in shapes().items()
        }
    )


def _codes(values: list[str], size: int) -> list[float]:
    return [identity(v) for v in values[:size]] + [0.0] * max(0, size - len(values))


def observation(s: State) -> Observation:
    def scaled(spec: dict[str, int]) -> list[float]:
        return [s[k] / unit for k, unit in spec.items()]

    progress = scaled(PROGRESS) + [identity(s["chapter"]), identity(s["map"])]
    progress += _codes(s["exitTypes"], 2)
    bounds = s["bounds"]
    progress += [x / 50 for x in bounds] if len(bounds) == 4 else [0.0] * 4
    gear = [identity(s[k]) for k in EQUIPMENT] + _codes(s["items"], 9) + _codes(s["upgrades"], 4)
    obs = {
        "player": np.asarray(scaled(PLAYER), np.float32),
        "progress": np.asarray(progress, np.float32),
        "traits": np.asarray(s["traits"], np.float32) / np.asarray(CAPS, np.float32),
        "hidden": np.asarray(
            [
                *((s["clues"] >> i) & 1 for i in range(6)),
                s["hiddenDoor"],
                s["hiddenSeen"],
                s["hiddenClear"] / 10,
                s["emperorCleared"],
                s["wins"] / 11,
            ],
            np.float32,
        ),
        "rays": np.asarray(s["rays"] or [16.0] * 16, np.float32) / 16,
        "equipment": np.asarray(gear, np.float32),
    }
    for key, (limit, units, names) in ENTITY_SPEC.items():
        width = len(units)
        data = np.asarray(s[key], np.float32).reshape(-1, width)[:limit]
        count = len(data)
        table = np.zeros((limit, 1 + width + len(names)), dtype=np.float32)
        table[:count, 0] = 1
        table[:count, 1 : width + 1] = data / np.asarray(units, np.float32)
        for i, field in enumerate(names):
            table[:count, width + 1 + i] = _codes(s[field], count)
        obs[key] = table
    for x in obs.values():
        np.nan_to_num(x, copy=False)
        np.clip(x, -1000, 1000, out=x)
    return obs
