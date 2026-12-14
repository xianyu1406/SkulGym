"""A synchronous Gymnasium wrapper around a live, isolated Skul process."""

from __future__ import annotations

import copy
from dataclasses import dataclass, replace
from typing import Any, cast

import gymnasium as gym

from .client import GameError, Session
from .config import CAPS, RunConfig, integer
from .spaces import (
    ACTION_DIMS,
    Action,
    Observation,
    State,
    button_mask,
    observation,
    observation_space,
)


@dataclass(frozen=True, slots=True)
class Reward:
    damage: float = 0.01
    taken: float = -0.05
    kill: float = 0.5
    boss: float = 10.0
    clear: float = 3.0
    advance: float = 1.0
    death: float = -10.0
    victory: float = 50.0
    clue: float = 2.0
    door: float = 5.0
    frame: float = -0.0002

    def calculate(self, before: State, after: State, *, cleared: bool) -> dict[str, float]:
        def diff(field: str) -> float:
            return max(0.0, float(after[field]) - float(before[field]))

        return {
            "damage": self.damage * diff("damage"),
            "taken": self.taken * diff("taken"),
            "kill": self.kill * diff("kills"),
            "boss": self.boss * diff("bossKills"),
            "clear": self.clear * int(cleared),
            "advance": self.advance * diff("room"),
            "death": self.death * int(after["outcome"] == "death"),
            "victory": self.victory * int(after["outcome"] == "victory"),
            "clue": self.clue * (after["clues"] & ~before["clues"]).bit_count(),
            "door": self.door * int(after["hiddenDoor"] and not before["hiddenDoor"]),
            "frame": self.frame * diff("frame"),
        }


class SkulEnv(gym.Env[Observation, Action]):
    """One player per process. A supplied Session is owned by its caller."""

    metadata = {"render_modes": []}

    def __init__(
        self,
        config: RunConfig | None = None,
        *,
        window: bool = False,
        reward: Reward | None = None,
        session: Session | None = None,
    ) -> None:
        super().__init__()
        self.config = config or RunConfig()
        self.current = self.config
        self.reward = reward or Reward()
        self.session = session or Session(window=window)
        self.owns = session is None
        self.action_space = gym.spaces.MultiDiscrete(list(ACTION_DIMS))
        self.observation_space = cast("gym.Space[Observation]", observation_space())
        self._state: State | None = None
        self._done = True
        self._steps = 0
        self._saw_combat = False
        self._rewarded = False

    @property
    def state(self) -> State:
        if self._state is None:
            raise gym.error.ResetNeeded("Call reset() first")
        return copy.deepcopy(self._state)

    def reset(
        self, *, seed: int | None = None, options: dict[str, Any] | None = None
    ) -> tuple[Observation, dict[str, Any]]:
        """Pass RunConfig fields in options to override only this episode."""
        cfg = replace(self.config, **(options or {}))
        if seed is not None:
            seed = integer(seed, "seed", -(2**31), 2**31 - 1)
        super().reset(seed=None if seed is None else seed & 0xFFFFFFFF)
        game_seed = int(self.np_random.integers(0, 2**31)) if seed is None else seed
        fields = cfg.payload(game_seed)
        self._done = True
        self._state = None
        self.session.start()
        if tuple(self.session.status["caps"]) != CAPS or not self.session.status["isolated"]:
            raise GameError("Unsupported talent table or no private save")
        r = self.session.call("reset", **fields)
        s = r["state"]
        if any(
            s[key] != fields[key] for key in ("seed", "difficulty", "rookie", "traits", "clues")
        ):
            raise GameError("The real game disagrees with the requested configuration")
        if fields["history"] and (
            s["wins"] != fields["wins"] or s["clearedLevel"] != fields["clearedThrough"]
        ):
            raise GameError("Dark Mirror progression mismatch")
        if cfg.start == "dark_skul" and (
            not s["hiddenSeen"] or s["blocked"] or "DarkSkul1" not in s["enemyNames"]
        ):
            raise GameError("Dark Skul has not actually entered combat")
        if (
            cfg.start == "emperor" or (cfg.start == "boss" and cfg.chapter == 6)
        ) and "Alexander1" not in s["enemyNames"]:
            raise GameError("Emperor not found")
        self._state = s
        self.current = cfg
        self._steps = 0
        self._rewarded = False
        self._saw_combat = bool(s["enemyCount"] or not s["cleared"])
        self._done = False
        return observation(s), {
            "state": self.state,
            "game_version": r["version"],
            "seed": game_seed,
        }

    def step(self, action: Action) -> tuple[Observation, float, bool, bool, dict[str, Any]]:
        if self._done or self._state is None:
            raise gym.error.ResetNeeded("Call reset() before starting a new episode")
        mask = button_mask(action)
        before = self._state
        self._done = True  # A failed transport must never silently repeat an action.
        s = self.session.call(
            "step",
            mask=mask,
            frames=int(self.current.frame_skip),
            **({"contactTest": True} if getattr(self, "_contact_test", False) else {}),
        )["state"]
        frames = s["frame"] - before["frame"]
        if not 0 < frames <= self.current.frame_skip:
            raise GameError("Invalid frame counter")
        self._steps += 1
        same = s["room"] == before["room"]
        if not same:
            self._rewarded = False
            self._saw_combat = False
        self._saw_combat |= bool(s["enemyCount"] or not s["cleared"])
        cleared = bool(
            same
            and self._saw_combat
            and not self._rewarded
            and s["cleared"]
            and not s["enemyCount"]
            and s["map"]
            and not s["blocked"]
            and not s["outcome"]
        )
        self._rewarded |= cleared
        parts = self.reward.calculate(before, s, cleared=cleared)
        reason = s["outcome"]
        if not reason and self.current.goal == "room" and cleared:
            reason = "room_clear"
        if not reason and self.current.goal == "boss" and s["bossKills"] > before["bossKills"]:
            reason = "boss_kill"
        terminated = bool(reason)
        truncated = not terminated and self._steps >= self.current.max_steps
        self._state = s
        self._done = terminated or truncated
        info = {
            "state": self.state,
            "rewards": parts,
            "frames": frames,
            "steps": self._steps,
            "reason": "time_limit" if truncated else reason,
        }
        return observation(s), sum(parts.values()), terminated, truncated, info

    def close(self) -> None:
        self._done = True
        self._state = None
        if self.owns:
            self.session.close()
