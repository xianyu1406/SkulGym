"""Batched PyTorch API. No host reads or iteration over environments in step()."""

import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import torch

from . import layout as L
from .config import Rules


def fingerprint(c: Rules) -> str:
    h = hashlib.sha256(json.dumps(asdict(c), sort_keys=True).encode())
    for name in ("kernels.py", "layout.py", "env.py", "battle.py"):
        h.update(Path(__file__).with_name(name).read_text(encoding="utf-8").encode())
    return h.hexdigest()


def divisors(c: Rules):
    speed = max(c.speed, c.dash_speed)
    vy = max(c.fall_limit, c.jump, c.air_jump)
    cooldown = max(1, c.dash_safe, c.hurt_safe)
    attack = max(c.atk_live + c.atk_wind + c.atk_end, c.skill_live + c.skill_wind + c.skill_end)
    boss = max(
        c.chase_ticks + c.chase_jitter,
        c.recover_ticks,
        c.pillar_wind,
        c.pillar_live,
        c.volley_wind,
        c.volley_live,
        c.swipe_live,
        c.swipe_wind,
    )
    bullet = [
        c.width,
        c.height,
        c.shot_speed,
        max(1, abs(c.shot_vy), abs(c.shot_vy + 7 * c.shot_spread)),
        c.shot_ttl,
    ]
    return [
        c.horizon,
        c.width,
        c.height,
        speed,
        vy,
        1,
        1,
        2,
        c.player_hp,
        c.dash_ticks,
        cooldown,
        max(1, c.dash_cd),
        max(1, c.skill_cd),
        2,
        attack,
        1,
        c.width,
        max(1, c.boss_speed),
        c.boss_hp,
        3,
        boss,
        3,
        1,
        c.width,
        1,
    ] + bullet * L.SLOTS


class WarpRunner:
    def __init__(self, buffers, n, device, repeat, block_dim):
        import warp as wp

        from .kernels import advance

        wp.init()
        self.cuda = device.type == "cuda"
        self.device = device
        self.torch_stream = torch.cuda.current_stream(device) if self.cuda else None
        self.stream = wp.stream_from_torch(self.torch_stream) if self.cuda else None
        self.arrays = [wp.from_torch(t, requires_grad=False) for t in buffers]
        self.commands = [
            wp.launch(
                advance,
                dim=n,
                inputs=[*self.arrays, op, -1, repeat],
                device=wp.device_from_torch(device),
                stream=self.stream,
                block_dim=block_dim if self.cuda else 1,
                record_cmd=True,
            )
            for op in range(4)
        ]

    def run(self, op, seed=-1):
        cmd = self.commands[op]
        if op in (1, 2):
            cmd.set_param_at_index(9, seed)
        cmd.launch(stream=self.stream)


class SkulGym:
    """Independent arenas. Keep each instance on its construction stream.

    Default outputs are owned by the caller. In reuse_buffers mode *all* exported
    views expire on the next mutation, including reset() and load_state().
    """

    num_actions = L.ACTIONS
    obs_dim = L.OBS

    def __init__(
        self,
        num_envs=4096,
        device="cuda",
        *,
        seed=0,
        config=None,
        backend=None,
        threads=8,
        reuse_buffers=False,
        layout="auto",
        block_dim=128,
    ):
        if type(num_envs) is not int or num_envs < 1:
            raise ValueError("num_envs must be positive")
        if layout not in ("auto", "soa", "aos") or block_dim not in (32, 64, 128, 256, 512):
            raise ValueError("invalid layout or block size")
        dev = torch.device(device)
        if dev.type == "cuda" and dev.index is None:
            dev = torch.device("cuda", torch.cuda.current_device())
        if dev.type not in ("cpu", "cuda"):
            raise ValueError("expected cpu or cuda")
        self.device = dev
        self.num_envs = n = num_envs
        self.config = c = config if config is not None else Rules()
        self.num_actions = L.BATTLE_ACTIONS if c.combat else L.ACTIONS
        self.rule_hash = fingerprint(c)
        self.backend = backend or "warp"
        self.reuse_buffers = reuse_buffers
        self.layout = ("soa" if dev.type == "cuda" else "aos") if layout == "auto" else layout
        self.threads = threads
        self.block_dim = block_dim

        def matrix(size, dtype):
            if self.layout == "soa":
                return torch.zeros((size, n), dtype=dtype, device=dev).T
            return torch.zeros((n, size), dtype=dtype, device=dev)

        self.state = matrix(L.STATE, torch.int32)
        self._c = torch.tensor(c.vector(), dtype=torch.int32, device=dev)
        if self._c.numel() != L.RULES:
            raise RuntimeError("regenerate simulator layout with tools/generate.py")
        self._scale = torch.tensor([1.0 / v for v in divisors(c)], dtype=torch.float32, device=dev)
        self.actions = torch.zeros(n, dtype=torch.int64, device=dev)
        self._out = matrix(L.FLOATS, torch.float32)
        self._flags = matrix(L.FLAGS, torch.bool)
        self._metrics = matrix(L.METRICS, torch.int32)
        self._selected = torch.zeros(n, dtype=torch.bool, device=dev)
        buffers = (
            self.state,
            self._c,
            self._scale,
            self.actions,
            self._out,
            self._flags,
            self._metrics,
            self._selected,
        )
        if self.backend == "warp":
            self._runner = WarpRunner(buffers, n, dev, c.repeat, block_dim)
        elif self.backend == "rust" and dev.type == "cpu" and self.layout == "aos":
            from .native import RustRunner

            self._runner = RustRunner(buffers, n, threads, c.repeat)
        else:
            raise ValueError("choose warp on cpu/cuda or rust on cpu with aos")
        self._views = self._result(self._out, self._flags, self._metrics)
        self.reset(seed=seed)

    def _result(self, out, flags, metrics):
        return (
            out[:, : L.OBS],
            out[:, -1],
            flags[:, L.TERMINATED],
            flags[:, L.TRUNCATED],
            {
                "action_mask": flags[:, : self.num_actions],
                "events": metrics[:, 3:],
                "final_observation": out[:, L.OBS : 2 * L.OBS],
                "rejected": flags[:, L.REJECTED],
                "won": flags[:, L.WON],
                "physics_steps": metrics[:, 0],
                "dealt": metrics[:, 1],
                "taken": metrics[:, 2],
            },
        )

    @property
    def action_mask(self):
        mask = self._flags[:, : self.num_actions]
        return mask if self.reuse_buffers else mask.clone()

    @property
    def obs(self):
        obs = self._out[:, : L.OBS]
        return obs if self.reuse_buffers else obs.clone()

    def _check_stream(self):
        if (
            self.device.type == "cuda"
            and torch.cuda.current_stream(self.device) != self._runner.torch_stream
        ):
            raise RuntimeError("Use the same PyTorch CUDA stream as at construction")

    def reset(self, seed=None, *, env_ids=None):
        """No seed advances the episode. A seed reproduces episode zero per row."""
        self._check_stream()
        if seed is not None and (type(seed) is not int or not 0 <= seed < 2**31):
            raise ValueError("seed must be an integer in [0, 2**31)")
        op = 1
        if env_ids is not None:
            ids = torch.as_tensor(env_ids, device=self.device)
            if ids.dtype == torch.bool:
                if ids.shape != self._selected.shape:
                    raise ValueError("reset mask must be [num_envs]")
                self._selected.copy_(ids)
            elif ids.ndim == 1 and (ids.numel() == 0 or ids.dtype in (torch.int32, torch.int64)):
                self._selected.zero_()
                self._selected.index_fill_(0, ids.long(), True)
            else:
                raise ValueError("env_ids must be a 1D vector of indices or a bool mask")
            op = 2
        self._runner.run(op, -1 if seed is None else seed)
        return self.obs

    def step(self, actions: torch.Tensor):
        self._check_stream()
        if actions is not self.actions:
            if (
                not isinstance(actions, torch.Tensor)
                or actions.shape != self.actions.shape
                or actions.device != self.device
                or actions.dtype not in (torch.int32, torch.int64)
            ):
                raise ValueError("actions must be int32/int64 [num_envs] on the environment device")
            self.actions.copy_(actions)
        self._runner.run(0)
        if self.reuse_buffers:
            return self._views
        return self._result(self._out.clone(), self._flags.clone(), self._metrics.clone())

    def save_state(self, env_ids=None):
        self._check_stream()
        x = self.state if env_ids is None else self.state[env_ids]
        return {"version": 1, "rules": self.rule_hash, "state": x.reshape(-1, L.STATE).clone()}

    def load_state(self, snapshot, env_ids=None):
        """Restore a trusted snapshot. Optional destination IDs allow branching."""
        self._check_stream()
        if snapshot.get("version") != 1 or snapshot.get("rules") != self.rule_hash:
            raise ValueError("incompatible snapshot version or rules")
        x = snapshot["state"]
        if x.dtype != torch.int32 or x.ndim != 2 or x.shape[1] != L.STATE:
            raise ValueError("invalid state dtype or shape")
        if env_ids is None:
            if x.shape != self.state.shape:
                raise ValueError("incorrect number of environments")
            self.state.copy_(x)
        else:
            ids = torch.as_tensor(env_ids, device=self.device, dtype=torch.long).reshape(-1)
            if ids.numel() != len(x):
                raise ValueError("incorrect number of destinations")
            self.state.index_copy_(0, ids, x.to(self.device))
        self._runner.run(3)
        return self.obs
