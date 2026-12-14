"""Batch ownership and public replay boundaries. Early termination is per row."""

import ctypes as ct
from dataclasses import replace
import json
from pathlib import Path

import torch

from .. import Rules, SkulGym, layout as L

ROOT = Path(__file__).resolve().parents[3]
CFG = ROOT / "configs/v5"
LIB = ROOT / "twin-native/target/release/skul_twin.dll"
PKEYS = "left right activate alert wake_wait stun reach wind period speed push_a push_b center_offset speed2 evasion damage_spread".split()
FIELDS = "valid action x y hp face began cast evading mode serial".split() + [
    f"{label}{j}"
    for j in (0, 1)
    for label in "x hp phase dir dealt cast contact avoided loss interrupted instance".split()
]
FIELDS += "before after deaths cd chain uses".split()
CODES = (0, 1, 2, 9, 10, 11, 6, 7, 8)


class Engine:
    def __init__(self, n, device="cuda", backend="warp", repeat=4, seed=1729, override=None):
        if repeat not in (1, 2, 4):
            raise ValueError("1, 2 or 4 ticks")
        self.n = n
        self.repeat = repeat
        self.backend = backend
        rules = json.loads((CFG / "physics.json").read_text()) | (override or {})
        self.params = rules
        values = [rules[k] for k in PKEYS] + rules["curve"]
        assert len(values) == 25
        self.c = replace(
            Rules.load(ROOT / "configs/v3/ent.json"), combat=1, dash_safe=rules["evasion"]
        )
        initial = SkulGym(n, device, config=self.c, reuse_buffers=True, seed=seed)
        self.device = dev = initial.device
        self.stream = torch.cuda.current_stream(dev) if dev.type == "cuda" else None
        self.s = initial.state.clone() if dev.type == "cuda" else initial.state.contiguous().clone()
        self.s[:, L.HP2] = self.c.boss_hp
        self.w = torch.zeros((n, 20), device=dev, dtype=torch.int32)
        self.w[:, 4] = 1
        self.w[:, 14] = 1
        self.w[:, 7] = rules["speed"]
        self.w[:, 17] = rules["speed2"]
        self.rule_buffer = initial._c
        self.parameter_buffer = torch.tensor(values, dtype=torch.int32, device=dev)
        self.command = torch.zeros(n, dtype=torch.int64, device=dev)
        self.slots = torch.zeros(n, dtype=torch.int32, device=dev)
        self.budget = torch.full((n,), repeat, dtype=torch.int32, device=dev)
        self.trace = torch.zeros((n, repeat, 39), device=dev, dtype=torch.int32)
        self.buffers = (
            self.s,
            self.w,
            self.rule_buffer,
            self.parameter_buffer,
            self.command,
            self.slots,
            self.budget,
            self.trace,
        )
        if backend == "rust":
            if dev.type != "cpu" or not all(x.is_contiguous() for x in self.buffers):
                raise ValueError("contiguous CPU only")
            self.launch = ct.CDLL(str(LIB)).step
            self.launch.argtypes = [ct.c_size_t] + [ct.c_void_p] * 8 + [ct.c_size_t]
            self.launch.restype = None
            self.args = (n, *(t.data_ptr() for t in self.buffers), repeat)
        elif backend == "warp":
            import warp as wp
            from .model import advance

            self.wpstream = wp.stream_from_torch(self.stream) if self.stream is not None else None
            self.arrays = [wp.from_torch(x, requires_grad=False) for x in self.buffers]
            self.launch = wp.launch(
                advance,
                dim=n,
                inputs=[*self.arrays, repeat],
                device=wp.device_from_torch(dev),
                stream=self.wpstream,
                block_dim=128 if self.wpstream is not None else 1,
                record_cmd=True,
            )
        else:
            raise ValueError(backend)

    def tick(self, codes, budget=None):
        if self.stream is not None and torch.cuda.current_stream(self.device) != self.stream:
            raise RuntimeError("wrong stream")
        self.command.copy_(codes)
        if budget is None:
            self.budget.fill_(self.repeat)
        else:
            self.budget.copy_(budget)
        if self.backend == "rust":
            self.launch(*self.args)
        else:
            self.launch.launch(stream=self.wpstream)
        return self.trace

    def lock(self):
        near = (self.s[:, L.X] - self.s[:, L.X2]).abs() < (self.s[:, L.X] - self.s[:, L.BX]).abs()
        self.slots.copy_(near.int())

    def save(self):
        return tuple(x.clone() for x in (self.s, self.w, self.slots))

    def load(self, bank, index=None, mask=None):
        for dest, source in zip((self.s, self.w, self.slots), bank, strict=True):
            x = source if index is None else source.index_select(0, index)
            if mask is None:
                dest.copy_(x)
            else:
                dest.copy_(torch.where(mask if dest.ndim == 1 else mask[:, None], x, dest))


def prepare(cases, device="cuda", backend="warp", vary=False, seed=1729, override=None):
    e = Engine(len(cases), device, backend, 1, seed, override)
    gen = torch.Generator(device=device).manual_seed(seed)
    if vary:
        for col in (7, 17):
            e.w[:, col].random_(47, 58, generator=gen)
    n = max(len(r["keys"]) for r in cases)
    seq = torch.tensor(
        [r["keys"] + [0] * (n - len(r["keys"])) for r in cases], device=device, dtype=torch.long
    ).T
    steps = torch.tensor([len(r["keys"]) for r in cases], device=device)
    for j, cmd in enumerate(seq.unbind()):
        e.tick(cmd, (steps > j).int())
    e.lock()
    return e.save()
