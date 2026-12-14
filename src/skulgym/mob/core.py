"""Batch ownership and public replay boundaries. Early termination is per row."""

import sys
import ctypes as ct
from dataclasses import replace
import json
from pathlib import Path

import torch

from .. import Rules, SkulGym, layout as L

ROOT = Path(__file__).resolve().parents[3]
CFG = ROOT / "configs/v5.2"
LIB = (
    ROOT
    / "mob-native/target/release"
    / ("skul_mob.dll" if sys.platform == "win32" else "libskul_mob.so")
)
PKEYS = "left right activate alert wake_wait stun reach wind period speed push_a push_b center_offset speed2 evasion damage_spread".split()

HEADER = (
    "valid code x y hp face began cast evading mode serial before after alive cd chain uses".split()
)
EVENT = "x hp phase face damage cast contact evade loss interrupt instance death".split()
ACTOR = "awake delay phase recovery face push instance speed x hp identity goal visible vx alarm hit".split()
ORIGIN = 12000
CODES = (0, 1, 2, 9, 10, 11, 6, 7, 8)


class Engine:
    def __init__(
        self, n, device="cuda", backend="warp", repeat=4, seed=1729, override=None, capacity=3
    ):
        if repeat not in (1, 2, 4):
            raise ValueError("1, 2 or 4 ticks")
        if n <= 0 or not 1 <= capacity <= 32:
            raise ValueError("capacity 1..32 and nonempty batch required")
        self.cap = capacity
        self.n = n
        self.repeat = repeat
        self.backend = backend
        rules = json.loads((CFG / "physics.json").read_text()) | (override or {})
        self.params = rules
        values = [rules[k] for k in PKEYS] + rules["curve"]
        assert len(values) == 25
        self.c = replace(
            Rules.load(ROOT / "configs/v3/ent.json"),
            combat=1,
            width=30000,
            spawn_x=ORIGIN,
            dash_safe=rules["evasion"],
        )
        initial = SkulGym(n, device, config=self.c, reuse_buffers=True, seed=seed)
        self.device = dev = initial.device
        self.stream = torch.cuda.current_stream(dev) if dev.type == "cuda" else None
        self.s = initial.state.clone() if dev.type == "cuda" else initial.state.contiguous().clone()

        self.w = torch.zeros((n, 8 + 16 * capacity), device=dev, dtype=torch.int32)
        self.entities = self.w[:, 8:].view(n, capacity, 16)
        self.rule_buffer = initial._c
        self.parameter_buffer = torch.tensor(values, dtype=torch.int32, device=dev)
        self.command = torch.zeros(n, dtype=torch.int64, device=dev)
        self.slots = torch.zeros(n, dtype=torch.int32, device=dev)
        self.budget = torch.full((n,), repeat, dtype=torch.int32, device=dev)
        self.trace = torch.zeros((n, repeat, 17 + 12 * capacity), device=dev, dtype=torch.int32)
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
            self.launch.argtypes = [ct.c_size_t] + [ct.c_void_p] * 8 + [ct.c_size_t] * 2
            self.launch.restype = None
            self.args = (n, *(t.data_ptr() for t in self.buffers), repeat, capacity)
        elif backend == "warp":
            import warp as wp
            from .model import advance

            self.wpstream = wp.stream_from_torch(self.stream) if self.stream is not None else None
            self.arrays = [wp.from_torch(x, requires_grad=False) for x in self.buffers]
            self.launch = wp.launch(
                advance,
                dim=n,
                inputs=[*self.arrays, repeat, capacity],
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
        a = self.entities
        ok = (a[:, :, 11] > 0) & (a[:, :, 9] > 0)
        d = (a[:, :, 8] - self.s[:, L.X, None]).abs() + (1 - a[:, :, 12]) * 100000
        self.slots.copy_(d.masked_fill(~ok, 1000000).argmin(1).masked_fill(~ok.any(1), -1).int())

    def save(self):
        return tuple(x.clone() for x in (self.s, self.w, self.slots))

    def load(self, bank, index=None, mask=None):
        for dest, source in zip((self.s, self.w, self.slots), bank, strict=True):
            x = source if index is None else source.index_select(0, index)
            if mask is None:
                dest.copy_(x)
            else:
                dest.copy_(torch.where(mask if dest.ndim == 1 else mask[:, None], x, dest))


def prepare(cases, device="cuda", backend="warp", capacity=3, seed=1729, override=None):
    # Host-side input packing only. Stepping and reset are batched on the device.
    e = Engine(len(cases), device, backend, 1, seed, override, capacity)
    raw = []
    for c in cases:
        actors = sorted(c["actors"], key=lambda a: a["id"])
        if len(actors) > capacity:
            raise OverflowError("entity capacity exceeded")
        if len({a["id"] for a in actors}) != len(actors) or any(a["id"] <= 0 for a in actors):
            raise ValueError("duplicate or invalid identity")
        if not any(a.get("goal", 1) and a.get("hp", 41) > 0 for a in actors):
            raise ValueError("no target")
        left, right = c.get("bounds", [-7636, 7769])
        origin = c.get("origin", ORIGIN)
        if not 300 <= left + origin <= origin <= right + origin <= 29700:
            raise ValueError("room boundaries")
        w = [
            0,
            0,
            0,
            origin + left,
            origin + right,
            c.get("reach", 1600),
            c.get("offset", -67),
            origin,
        ]
        for a in actors:
            if not left <= a["x"] <= right:
                raise ValueError("entity outside floor")
            w.extend(
                [
                    a.get("awake", 1),
                    a.get("delay", 0),
                    a.get("phase", 0),
                    a.get("recovery", 0),
                    a.get("face", -1 if a["x"] > 0 else 1),
                    a.get("push", 0),
                    a.get("instance", 0),
                    a.get("speed", 53),
                    a["x"] + origin,
                    a.get("hp", 41),
                    a["id"],
                    a.get("goal", 1),
                    a.get("visible", 1),
                    0,
                    0,
                    0,
                ]
            )
        raw.append(w + [0] * (capacity - len(actors)) * 16)
    e.w.copy_(torch.tensor(raw, dtype=torch.int32, device=device))
    e.s[:, L.X] = e.w[:, 7]
    e.s[:, L.RNG] = torch.tensor(
        [c.get("rng", seed + i * 13) % 99991 + 1 for i, c in enumerate(cases)], device=device
    )
    e.lock()
    seqs = [c.get("keys", []) for c in cases]
    lengths = torch.tensor(list(map(len, seqs)), device=device)
    duration = max(map(len, seqs))
    if duration:
        commands = torch.tensor(
            [q + [0] * (duration - len(q)) for q in seqs], device=device, dtype=torch.long
        ).T
        for j, key in enumerate(commands.unbind()):
            e.tick(key, (lengths > j).int())
    e.lock()
    return e.save()


def take(bank, ix):
    return tuple(x.index_select(0, ix) for x in bank)
