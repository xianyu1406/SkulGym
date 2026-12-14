"""Optional action tapes. Export is explicit and never on the training step path."""

import json
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np
import torch

from . import layout as L
from .config import Rules
from .env import SkulGym, fingerprint


@dataclass
class Tape:
    config: Rules
    initial: torch.Tensor
    actions: torch.Tensor
    final: torch.Tensor

    def __post_init__(self):
        if (
            self.initial.ndim != 2
            or self.initial.shape[1] != L.STATE
            or self.final.shape != self.initial.shape
            or self.initial.dtype != torch.int32
            or self.final.dtype != torch.int32
            or self.actions.ndim != 2
            or self.actions.dtype != torch.int64
            or self.actions.shape[1] != len(self.initial)
            or not len(self.actions)
            or not len(self.initial)
        ):
            raise ValueError("invalid tape matrices")

    def save(self, path):
        metadata = {"version": 1, "config": asdict(self.config), "rules": fingerprint(self.config)}
        with Path(path).open("wb") as f:
            np.savez_compressed(
                f,
                metadata=json.dumps(metadata),
                initial=self.initial.cpu().numpy(),
                actions=self.actions.cpu().numpy(),
                final=self.final.cpu().numpy(),
            )

    @classmethod
    def load(cls, path):
        with np.load(path, allow_pickle=False) as z:
            meta = json.loads(z["metadata"].item())
            c = Rules(**meta["config"])
            if meta["version"] != 1 or meta["rules"] != fingerprint(c):
                raise ValueError("incompatible simulator or rules")
            return cls(c, *(torch.from_numpy(z[k]) for k in ("initial", "actions", "final")))

    def select(self, index):
        if not 0 <= index < len(self.initial):
            raise IndexError("invalid replay index")
        return Tape(
            self.config,
            self.initial[index : index + 1],
            self.actions[:, index : index + 1],
            self.final[index : index + 1],
        )

    def verify(self, device="cpu", backend="warp"):
        env = SkulGym(
            len(self.initial), device, backend=backend, config=self.config, reuse_buffers=True
        )
        env.load_state({"version": 1, "rules": env.rule_hash, "state": self.initial})
        for a in self.actions.to(device).unbind(0):
            env.step(a)
        if not torch.equal(env.state.cpu(), self.final.cpu()):
            raise ValueError("replay diverged from recorded final state")


class Recorder:
    """Record a contiguous sequence of decisions, including automatic resets.

    Explicit reset/load calls are boundaries. Start a new recorder afterwards.
    """

    def __init__(self, env):
        self.env = env
        self.initial = env.save_state()["state"]
        self.actions = []

    def step(self, actions):
        result = self.env.step(actions)
        self.actions.append(self.env.actions.clone())
        return result

    def tape(self):
        if not self.actions:
            raise ValueError("no recorded actions")
        return Tape(
            self.env.config, self.initial, torch.stack(self.actions), self.env.save_state()["state"]
        )


class FramePlayer:
    """Inspect one recorded row, including intermediate ticks of action repeats."""

    def __init__(self, tape, index=0):
        row = tape.select(index)
        self.actions = row.actions.cpu()
        self.repeat = row.config.repeat
        self.final = row.final.cpu()
        self.env = SkulGym(1, "cpu", config=replace(row.config, repeat=1), reuse_buffers=True)
        self.start = {"version": 1, "rules": self.env.rule_hash, "state": row.initial.cpu()}
        self.rewind()

    def rewind(self):
        self.env.load_state(self.start)
        self.cursor = self.remaining = self.held = self.frames = 0
        self.done = False

    def advance(self):
        if self.done:
            return
        first = self.remaining == 0
        if first:
            a = self.actions[self.cursor]
            self.cursor += 1
            self.remaining = self.repeat
        else:
            a = self.env.actions.fill_(self.held)
        can_move = bool(self.env.config.motion_v2 and self.env.state[0, L.MOVE] == 0)
        _, _, term, trunc, info = self.env.step(a)
        if first:
            # Press jump/skill/dash once. Carry only accepted directional input.
            key = int(a[0])
            carry = not info["rejected"][0] or (can_move and 3 <= key < 6)
            self.held = key % 3 if carry and 0 <= key < 6 else 0
            if self.env.config.combat:
                from .combat import hold

                self.held = hold(key)
        self.frames += 1
        self.remaining = 0 if term[0] or trunc[0] else self.remaining - 1
        self.done = self.cursor == len(self.actions) and self.remaining == 0
        if self.done and not torch.equal(self.final, self.env.state):
            raise ValueError("frame replay diverged")
