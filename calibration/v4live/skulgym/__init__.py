"""SkulGym • Windows Steam build 20492693."""

from gymnasium.envs.registration import register, registry

from .client import GameError, Session
from .config import CAPS, CLUES, TRAITS, RunConfig, witch_levels
from .env import Reward, SkulEnv
from .spaces import BUTTONS, buttons

__all__ = [
    "BUTTONS",
    "CAPS",
    "CLUES",
    "TRAITS",
    "GameError",
    "Reward",
    "RunConfig",
    "Session",
    "SkulEnv",
    "buttons",
    "witch_levels",
]

if "Skul-v0" not in registry:
    register(id="Skul-v0", entry_point="skulgym:SkulEnv", nondeterministic=True)
