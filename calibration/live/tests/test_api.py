"""Offline checks. No Steam, Unity or saved games are accessed."""

from __future__ import annotations

from typing import Any

import gymnasium as gym
import numpy as np
import pytest

from skulgym import (
    BUTTONS,
    CAPS,
    CLUES,
    TRAITS,
    GameError,
    Reward,
    RunConfig,
    Session,
    SkulEnv,
    buttons,
    witch_levels,
)
from skulgym.config import clue_mask, mode
from skulgym.demo import chase
from skulgym.spaces import (
    EQUIPMENT,
    PLAYER,
    PROGRESS,
    button_mask,
    observation,
    observation_space,
)


@pytest.mark.parametrize("dm", range(11))
def test_difficulty(dm: int) -> None:
    p = RunConfig(difficulty=dm).payload(123)
    assert (p["difficulty"], p["rookie"], p["clearedThrough"], p["wins"]) == (dm, False, dm - 1, dm)
    assert mode(f"dm{dm}") == mode(f"魔镜{dm}") == mode(dm)


def test_standard_and_mirror_zero() -> None:
    assert mode("normal") == (-1, False)
    assert mode("新手") == (-1, True)
    assert mode(0) == (0, False)
    assert RunConfig(start="castle").payload(-1)["chapter"] == 0
    p = RunConfig(difficulty=0, cleared_through=10, wins=100).payload(-2147483648)
    assert p["clearedThrough"] == 10 and p["wins"] == 100


@pytest.mark.parametrize("i", range(12))
def test_traits(i: int) -> None:
    t = TRAITS[i]
    for n in range(t.maximum + 1):
        expected = tuple(n if j == i else 0 for j in range(12))
        assert witch_levels({t.key: n}) == witch_levels({t.label: n}) == expected
    with pytest.raises(ValueError):
        witch_levels({t.key: t.maximum + 1})
    with pytest.raises(ValueError):
        witch_levels({t.key: 1, t.label: 1})


def test_common_profiles() -> None:
    assert witch_levels("max") == CAPS == (10, 10, 2, 2) * 3
    assert witch_levels("none") == tuple([0] * 12)
    assert RunConfig(difficulty=0, start="dark_skul").payload(1)["clues"] == 63
    assert RunConfig(difficulty=3, start="emperor").payload(0)["chapter"] == 6
    assert RunConfig(difficulty=10, start="hidden_gate", clues=CLUES[:5]).payload(0)["clues"] == 31
    assert clue_mask("all") == clue_mask(CLUES) == 63
    assert clue_mask("none") == 0
    assert clue_mask("BlackMarket") == 32
    for n in range(64):
        assert clue_mask([c for i, c in enumerate(CLUES) if n & 1 << i]) == n


@pytest.mark.parametrize(
    "bad",
    [
        {"difficulty": -1},
        {"difficulty": 11},
        {"difficulty": False},
        {"difficulty": "hard"},
        {"start": "unknown"},
        {"start": "boss", "chapter": 6},
        {"start": "hidden_gate"},
        {"start": "dark_skul", "difficulty": 1, "clues": 62},
        {"clues": 64},
        {"difficulty": 3, "wins": 2},
        {"difficulty": 3, "cleared_through": 1},
        {"start": "combat", "chapter": 2},
        {"goal": "abc"},
        {"frame_skip": 0},
        {"frame_skip": 121},
        {"skip_story": 1},
        {"traits": {"未知": 3}},
        {"traits": [0] * 11},
        {"traits": "unlimited"},
        {"traits": {"重组": -1}},
    ],
)
def test_bad_config(bad: dict[str, Any]) -> None:
    with pytest.raises(ValueError):
        RunConfig(**bad)


def test_controls() -> None:
    assert button_mask(buttons()) == 0
    for i, name in enumerate(BUTTONS):
        assert button_mask(buttons(name)) == 1 << i
    assert button_mask(buttons("right", "jump", "attack")) == 82
    for bad in (("left", "right"), ("up", "down"), ("unbound",)):
        with pytest.raises(ValueError):
            buttons(*bad)
    for a in (np.ones(3, dtype=int), np.zeros(16, dtype=float), np.full(16, 4)):
        with pytest.raises(ValueError):
            button_mask(a)


def sample() -> dict[str, Any]:
    s: dict[str, Any] = {key: 0 for key in (*PLAYER, *PROGRESS)}
    s.update({key: "" for key in EQUIPMENT})
    s.update(
        chapter="Chapter1",
        map="Entry",
        traits=CAPS,
        bounds=[],
        rays=[],
        objects=[],
        objectNames=[],
        items=[],
        upgrades=[],
        projectiles=[1] * 6,
        enemies=[2] * 13,
        enemyNames=["test"],
        enemyMotions=["walk"],
        exitTypes=[],
        clues=33,
        hiddenDoor=False,
        hiddenSeen=False,
        hiddenClear=-1,
        emperorCleared=False,
        wins=3,
    )
    return s


def test_observation_shapes_and_padding() -> None:
    obs = observation(sample())
    assert observation_space().contains(obs)
    assert obs["enemies"][0, 0] == 1
    assert not obs["enemies"][1:].any()
    assert obs["traits"].sum() == 12
    assert obs["hidden"][:6].tolist() == [1, 0, 0, 0, 0, 1]
    assert obs["rays"].min() == 1
    assert not obs["objects"].any()


class Frames(Session):
    """Scripted transport fixture. There is no game simulation in this fixture."""

    def __init__(self, *states: dict[str, Any]) -> None:
        self.remaining = iter(states)
        self.status = {"isolated": True, "caps": CAPS}

    def start(self) -> Session:
        return self

    def call(self, op: str, **kwargs: Any) -> dict[str, Any]:
        return {"state": next(self.remaining), "version": "fixture"}


def record(**kwargs: Any) -> dict[str, Any]:
    s = sample()
    s.update(
        rookie=False,
        difficulty=-1,
        traits=[0] * 12,
        seed=12345,
        frame=0,
        clues=0,
        damage=0,
        taken=0,
        outcome="",
        hiddenDoor=False,
        enemyCount=1,
    )
    s.update(kwargs)
    return s


@pytest.mark.parametrize(
    "goal,mode", [("room", "room_clear"), ("boss", "boss_kill"), ("run", "time_limit")]
)
def test_episode_end_and_fresh_arrays(goal: str, mode: str) -> None:
    start = record()
    final = record(
        frame=4, cleared=True, bossKills=1, enemyCount=0, enemies=[], enemyNames=[], enemyMotions=[]
    )
    with SkulEnv(RunConfig(goal=goal, max_steps=1), session=Frames(start, final)) as env:
        with pytest.raises(gym.error.ResetNeeded):
            _ = env.state
        old, initial = env.reset(seed=12345)
        initial["state"]["frame"] = 77
        obs, r, done, truncated, info = env.step(buttons("attack"))
        assert r > 0 and done == (goal != "run") and done != truncated and info["reason"] == mode
        assert old["enemies"][0, 0] == 1 and obs["enemies"][0, 0] == 0
        with pytest.raises(gym.error.ResetNeeded):
            env.step(buttons())


def test_no_reward_loop_on_cleared_room() -> None:
    cleared = record(frame=4, cleared=True, enemyCount=0, enemies=[], enemyNames=[])
    with SkulEnv(session=Frames(record(), cleared, dict(cleared, frame=8))) as env:
        env.reset(seed=12345)
        assert env.step(buttons())[4]["rewards"]["clear"] > 0
        assert env.step(buttons())[4]["rewards"]["clear"] == 0


def test_bad_response_requires_reset() -> None:
    with SkulEnv(session=Frames(record(seed=123), record(), record(frame=999))) as env:
        with pytest.raises(GameError):
            env.reset(seed=12345)
        env.reset(seed=12345)
        with pytest.raises(GameError):
            env.step(buttons())


@pytest.mark.parametrize(
    "state",
    [
        record(),
        record(blocked=True),
        record(enemies=[-5, 2], dashReady=True),
        record(enemies=[3, -2], skill1Ready=True, skill2Ready=True),
        record(enemyNames=[]),
    ],
)
def test_demo_actions(state: dict[str, Any]) -> None:
    for n in range(40):
        assert 0 <= button_mask(chase(state, n)) < 2**18


def test_delta_rewards_do_not_count_initial_flags() -> None:
    s = dict(
        damage=40,
        taken=1,
        kills=2,
        bossKills=0,
        room=2,
        outcome="",
        frame=8,
        clues=3,
        hiddenDoor=False,
    )
    nxt = dict(s, damage=55, frame=12, clues=7, hiddenDoor=True, outcome="death")
    r = Reward().calculate(s, nxt, cleared=False)
    assert r["damage"] == 0.15 and r["kill"] == 0 and r["taken"] == 0
    assert r["clue"] == 2 and r["door"] == 5 and r["death"] == -10
    assert sum(Reward().calculate(s, s, cleared=False).values()) == 0
