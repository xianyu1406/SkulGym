"""V5.3 compositional backend. One melee tick, then resolve all outstanding projectiles.
Auxiliary state is part of each snapshot; visibility is independent of collision.
"""

from pathlib import Path
import json, sys, ctypes as ct
import torch
from ..mob.core import Engine, prepare, ROOT, L, take
from ..mob.env import Mob

LIB = (
    ROOT
    / "volley-native/target/release"
    / ("skul_volley.dll" if sys.platform == "win32" else "libskul_volley.so")
)
CFG = ROOT / "configs/v5.3/physics.json"
ORBFIELDS = ("id", "owner", "x", "y", "vx", "vy", "age", "visible")


class Engine53(Engine):
    def __init__(self, n, device="cuda", backend="warp", repeat=4, capacity=8, projectiles=24):
        super().__init__(n, device, backend, 1, capacity=capacity)
        if not 1 <= projectiles <= 128:
            raise ValueError("projectile capacity")
        self.repeat = repeat
        self.pcap = projectiles
        zero = lambda *dims: torch.zeros((n, *dims), device=device, dtype=torch.int32)
        self.shots = zero(projectiles, 8)
        self.keeper = zero(2, 4)
        self.control = zero(8)
        self.plan = zero(capacity, 8)
        self.clock = zero()
        self.receipt = zero(10 + 3 * projectiles)
        self.history = zero(repeat, 10 + 3 * projectiles)
        self.allframes = zero(repeat, 17 + 12 * capacity)
        self.before = zero(2)
        self.storage = (
            self.s,
            self.w,
            self.slots,
            self.shots,
            self.keeper,
            self.control,
            self.plan,
            self.clock,
        )
        self.feed = (
            self.s,
            self.control,
            self.keeper,
            self.shots,
            self.receipt,
            self.trace,
            self.before,
        )
        if backend == "rust":
            self.pulse = ct.CDLL(str(LIB)).pulse
            self.pulse.argtypes = [ct.c_size_t] + [ct.c_void_p] * 7 + [ct.c_size_t] * 2
            self.pulse.restype = None
            self.ptr = (n, *(q.data_ptr() for q in self.feed), projectiles, self.trace.shape[2])
        else:
            import warp as wp
            from .model import pulse

            self.wparr = [wp.from_torch(v, requires_grad=False) for v in self.feed]
            self.pulse = wp.launch(
                pulse,
                dim=n,
                inputs=[*self.wparr, projectiles],
                device=wp.device_from_torch(self.device),
                stream=self.wpstream,
                record_cmd=True,
                block_dim=128 if self.wpstream else 1,
            )

    def load(self, bank, index=None, mask=None):
        if len(bank) != len(self.storage):
            raise ValueError("missing threat state")
        for dst, src in zip(self.storage, bank, strict=True):
            x = src if index is None else src.index_select(0, index)
            if x.shape != dst.shape:
                raise ValueError("snapshot cardinality")
            dst.copy_(
                x if mask is None else torch.where(mask.view(self.n, *([1] * (x.ndim - 1))), x, dst)
            )

    def save(self):
        return tuple(v.clone() for v in self.storage)

    def check(self):
        if self.control[:, 5].any():
            raise OverflowError("projectile budget exceeded; trajectory cannot be scored")

    def tick(self, codes, budget=None):
        if budget is None:
            budget = torch.full_like(self.clock, self.repeat)
        for j in range(self.repeat):
            key = codes if j == 0 else torch.where((codes >= 6) & (codes <= 8), 0, codes % 3)
            active = (j < budget) & (self.slots >= 0) & (self.s[:, L.HP] > 0)
            self.before.copy_(self.s[:, L.X : L.X + 2])
            self.clock += active.int()
            t = self.clock[:, None]
            a = self.entities
            p = self.plan
            alive = active[:, None] & (a[:, :, 9] > 0)
            planned = (p[:, :, 0] > 0) & alive
            # Passive patrol precedes pursuit. Neighbours share an alarm when
            # an approaching member comes within range or is struck.
            waiting = (
                planned
                & (a[:, :, 1] > 0)
                & (a[:, :, 2] == 0)
                & (a[:, :, 3] == 0)
                & (a[:, :, 6] == 0)
            )
            travel = waiting & (t > p[:, :, 1]) & (t <= p[:, :, 2])
            delta = p[:, :, 3] * travel
            a[:, :, 8] += delta
            a[:, :, 4] = torch.where(travel, delta.sign(), a[:, :, 4])
            prox = ((a[:, :, 8] - self.before[:, 0, None]).abs() <= p[:, :, 4]) & planned
            ping = (prox | (a[:, :, 3] > 0)) & alive
            gap = (a[:, :, 8, None] - a[:, None, :, 8]).abs()
            relay = ((gap <= 3450) & ping[:, None, :]).any(2)
            early = waiting & (prox | relay) & (p[:, :, 4] > 0) & (p[:, :, 6] == 0)
            a[:, :, 1] = torch.where(early, a[:, :, 1].clamp_max(2), a[:, :, 1])
            frac = (t * p[:, :, 0] + 50) // 100 - ((t - 1) * p[:, :, 0] + 50) // 100
            a[:, :, 7] = torch.where(planned, frac, a[:, :, 7])
            recovering = planned & (a[:, :, 3] == 1)
            casting = a[:, :, 2].clone()
            # Raw motion can stay idle for multiple ticks after Hit ends.
            # A censored repeat-hit window is never treated as a known wait of zero.
            lag = t - p[:, :, 6]
            line = a[:, :, 4].clone()
            # The V5.2 core remains the sole authority for melee events.
            f = super().tick(key, active.int())
            # Small post-hit delay and lock-direction correction are conditional
            # on a real recovery edge, never on a test label.
            ended = recovering & (a[:, :, 3] == 0) & (a[:, :, 9] > 0)
            struck = planned & (a[:, :, 15] > 0)
            p[:, :, 6] = torch.where(struck, t, p[:, :, 6])
            salt = (p[:, :, 7] + t * 31 + casting * 13) % 100
            rapid = (lag <= 24) & (lag < t)
            chance = torch.where(rapid, 52, torch.where(casting > 0, 54, 25))
            wait = torch.where(salt < chance, 6 + (t + p[:, :, 7] * 17) % 26, 1)
            p[:, :, 5] = torch.where(struck & (p[:, :, 7] > 0), wait, p[:, :, 5])
            # V5.2 moves on the final recovery tick, so postpone the move
            # if it is still in the measured idle period.
            walked = ended & (a[:, :, 1] == 0) & (a[:, :, 13] != 0)
            a[:, :, 8] -= a[:, :, 13] * walked
            a[:, :, 13].masked_fill_(walked, 0)
            a[:, :, 1] = torch.where(ended, p[:, :, 5] - 1, a[:, :, 1])
            a[:, :, 4] = torch.where(
                ended & ((a[:, :, 8] - self.before[:, 0, None]).abs() < 67), line, a[:, :, 4]
            )
            a[:, :, 13] += delta
            tap = (f[:, 0, 6] == 7) & ((key == 7) | (key == 8))
            self.s[:, L.INTENT] = torch.where(tap, (key == 8).int() * 2 - 1, self.s[:, L.INTENT])
            if self.backend == "rust":
                self.pulse(*self.ptr)
            else:
                self.pulse.launch(stream=self.wpstream)
            self.history[:, j].copy_(self.receipt)
            self.allframes[:, j].copy_(f[:, 0])
        return self.allframes


def setup(cases, device, backend="warp", cap=8, projectiles=24):
    cfg = json.loads(CFG.read_text(encoding="utf8"))
    initial = [
        q | dict(keys=[], bounds=[max(300 - q["origin"], q["bounds"][0]), q["bounds"][1]])
        for q in cases
    ]
    bank = prepare(initial, device, backend, cap)
    e = Engine53(len(cases), device, backend, 1, cap, projectiles)
    Engine.load(e, bank)
    controls = []
    keepers = []
    plans = []
    for c in cases:
        origin = c["origin"]
        if c["bounds"][0] + origin < e.c.player_half:
            raise ValueError("outside collision boundary")
        keepers.append(
            [
                [i + 1, (origin + v) * 100, 300000, 0] if c.get("ranged") else [0] * 4
                for i, v in enumerate((-10000, 9750))
            ]
        )
        controls.append(
            [
                cfg["threshold"] * 100,
                cfg["arming"] + cfg["wind"],
                cfg["rearm"],
                cfg["pad"] * 100,
                0,
                0,
                cfg["visible_ticks"] + 1,
                cfg["hp_delta"],
            ]
        )
        plans.append(
            [a.get("plan", [0] * 8) for a in sorted(c["actors"], key=lambda a: a["id"])]
            + [[0] * 8] * (cap - len(c["actors"]))
        )
    e.control.copy_(torch.tensor(controls, device=device))
    e.keeper.copy_(torch.tensor(keepers, device=device))
    e.plan.copy_(torch.tensor(plans, device=device))
    e.s[:, L.FACE] = 1
    e.s[:, L.INTENT] = 1
    e.w[:, 3] = torch.tensor([q["origin"] + q["bounds"][0] for q in cases], device=device)
    seq = [c.get("keys", []) for c in cases]
    steps = torch.tensor([len(q) for q in seq], device=device)
    horizon = max(map(len, seq))
    commands = torch.tensor(
        [q + [0] * (horizon - len(q)) for q in seq], device=device, dtype=torch.long
    )
    for j in range(horizon):
        e.tick(commands[:, j], (steps > j).int())
    e.lock()
    e.check()
    return e.save()


class Volley(Mob):
    def __init__(
        self,
        bank,
        device="cuda",
        backend="warp",
        n=None,
        repeat=4,
        horizon=720,
        seed=531,
        auto=False,
    ):
        n = n or len(bank[0])
        super().__init__(
            n=n,
            bank=bank[:3],
            device=device,
            backend=backend,
            repeat=repeat,
            auto=False,
            horizon=horizon,
            seed=seed,
        )
        self.bank = bank
        self.autoreset = auto
        self.engine = Engine53(n, device, backend, repeat, self.cap, bank[3].size(1))
        self._reset(torch.arange(n, device=device) % len(bank[0]))

    def advance(self, actions):
        r, t, u, m = super().advance(actions)
        events = self.engine.history
        harm = events[:, :, 5].sum(1).int()
        self.harm += harm
        old = m["clean"]
        m["clean"] = old & (self.harm == 0)
        r = r - 1.5 * harm - 9.0 * (old & ~m["clean"])
        m.update(
            keeper_loss=harm,
            melee_loss=m["loss"],
            loss=m["loss"] + harm,
            total_loss=self.harm.clone(),
            projectiles=events,
            overflow=events[:, :, 2].sum(1),
            contact=events[:, :, 3].sum(1),
            evaded=events[:, :, 4].sum(1),
        )
        if self.autoreset:
            self._reset(mask=t | u)
        return r, t, u, m
