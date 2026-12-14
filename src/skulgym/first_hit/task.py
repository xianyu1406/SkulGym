"""Short episodes on the stock V3 engine. Only time is iterated in Python."""

from pathlib import Path

import torch

from .. import layout as L
from ..config import Rules
from ..env import SkulGym
from .interface import ACTIONS, LIMIT, REPEAT
from .targets import bind_slots

ROOT = Path(__file__).resolve().parents[3]
DEFAULT = ROOT / "configs/v3.5/ent.json"
TRACE = (
    "age",
    "code",
    "x",
    "y",
    "facing",
    "ground",
    "hp",
    "target_dx",
    "target_dy",
    "target_hp",
    "target_slot",
    "onset",
    "cast",
    "targets",
    "taken",
    "target_loss",
    "other_loss",
    "status",
    "active",
)
SUCCESS, TRADE, HURT, WRONG, TIMEOUT = 1, 2, 3, 4, 5


def prepare(cases, device="cuda", backend="warp", config=DEFAULT):
    """Generate *reachable* starts from input prefixes. No state taken from real play."""
    n = len(cases)
    c = Rules.load(config)
    if c.repeat != 1 or c.combat != 3 or c.targets != 2 or c.horizon <= LIMIT + 128:
        raise ValueError("need V3 Ent tick preset with a longer outer horizon")
    base = SkulGym(n, device, config=c, backend=backend, reuse_buffers=True, seed=13791)
    length = max(len(case["keys"]) for case in cases)
    commands = torch.tensor(
        [case["keys"] + [0] * (length - len(case["keys"])) for case in cases], device=device
    ).T.contiguous()
    index = torch.tensor([len(case["keys"]) for case in cases], device=device)
    bank = base.state.clone()
    for j, a in enumerate(commands.unbind(), 1):
        base.step(a)
        bank = torch.where((index == j)[:, None], base.state, bank)
    ids = bind_slots(bank, c, "first")[:, 0]
    if not (
        (ids >= 0)
        & (bank[:, L.HP] == 100)
        & (bank[:, L.GROUND] == 1)
        & (bank[:, L.MOVE] == 0)
        & (bank[:, L.VX] == 0)
    ).all():
        raise ValueError("preparation must be clean, stationary and grounded")
    return bank.contiguous(), ids


def target(s, slots):
    mask = slots == 0
    hp = torch.where(mask, s[:, L.BHP], s[:, L.HP2])
    x = torch.where(mask, s[:, L.BX], s[:, L.X2]) - s[:, L.X]
    y = torch.where(mask, s[:, L.BY], s[:, L.Y2]) - s[:, L.Y]
    ok = (hp > 0) & (slots >= 0)
    return torch.where(ok, x, 0), torch.where(ok, y, 0), hp, ok


def features(s, slots, old_x, span, previous, table):
    dx, dy, _, ok = target(s, slots)
    vel = (s[:, L.X] - old_x).float() * (60 / 5000) / span.clamp_min(1)
    core = torch.stack(
        [
            dx / 4000,
            dx.abs() / 4000,
            dy / 2000,
            ok.float(),
            torch.where(span > 0, vel, 0.0),
            (span > 0).float(),
            s[:, L.FACE].float(),
            s[:, L.GROUND].float(),
        ],
        1,
    )
    return torch.cat((core, (previous[:, None] == table).float()), 1)


def classify(hit, hurt, other, limit):
    return torch.where(
        hit,
        torch.where(hurt, TRADE, SUCCESS),
        torch.where(hurt, HURT, torch.where(other, WRONG, torch.where(limit, TIMEOUT, 0))),
    )


class FirstHit:
    """No action masks. An attack is a rising edge, then only direction is held.

    State is restored for finished rows before another row can advance. Base
    terminal conditions are unreachable before this task's first HP change.
    """

    def __init__(
        self,
        cases,
        n=1024,
        device="cuda",
        seed=3501,
        backend="warp",
        repeat=REPEAT,
        auto=True,
        horizon=LIMIT,
        trace=False,
        bank=None,
    ):
        if repeat not in (1, 4, 7) or not 1 <= horizon <= LIMIT:
            raise ValueError("window")
        self.device = torch.device(device)
        self.repeat = repeat
        self.horizon = horizon
        self.auto = auto
        self.n = n
        self.trace = trace
        self.env = SkulGym(
            n, device, config=Rules.load(DEFAULT), backend=backend, reuse_buffers=True, seed=13791
        )
        self.bank, self.ids = bank if bank is not None else prepare(cases, device, backend)
        self.g = torch.Generator(device=device).manual_seed(seed)
        self.codes = torch.tensor(ACTIONS, device=device, dtype=torch.long)
        self.age = torch.zeros(n, device=device, dtype=torch.long)
        self.slot = torch.empty_like(self.age)
        self.index = torch.empty_like(self.age)
        self.finished = torch.zeros(n, device=device, dtype=torch.bool)
        self.input = self.reset()

    def sample(self):
        return torch.randint(len(self.bank), (self.n,), device=self.device, generator=self.g)

    def reset(self, index=None, mask=None):
        if index is None:
            index = self.sample()
        if mask is None:
            mask = torch.ones_like(self.finished)
        self.index.copy_(torch.where(mask, index, self.index))
        self.env.state.copy_(
            torch.where(mask[:, None], self.bank.index_select(0, index), self.env.state)
        )
        self.slot.copy_(torch.where(mask, self.ids.index_select(0, index), self.slot))
        self.age.masked_fill_(mask, 0)
        self.finished.masked_fill_(mask, False)
        empty = features(
            self.env.state,
            self.slot,
            self.env.state[:, L.X],
            self.age * 0,
            self.age * 0 - 1,
            self.codes,
        )
        self.input = torch.where(mask[:, None], empty, getattr(self, "input", empty))
        return self.input

    def step(self, actions):
        """Accept network class indices 0..5. Emit strict outcome and pre-reset policy state."""
        cmd = self.codes.index_select(0, actions)
        direction = cmd % 3
        s = self.env.state
        old_x = s[:, L.X].clone()
        old_dx = target(s, self.slot)[0].abs()
        age0 = self.age.clone()
        running = ~self.finished
        was_running = running
        status = torch.zeros_like(self.age)
        miss = torch.zeros_like(self.finished)
        pressed = cmd >= 9
        logs = []
        for j in range(self.repeat):
            prior = s.clone()
            tick = cmd if j == 0 else direction
            self.env.step(tick)
            s.copy_(torch.where(running[:, None], s, prior))
            dx, dy, hp, _ = target(s, self.slot)
            loss1 = prior[:, L.BHP] - s[:, L.BHP]
            loss2 = prior[:, L.HP2] - s[:, L.HP2]
            loss = torch.where(self.slot == 0, loss1, loss2)
            other = torch.where(self.slot == 0, loss2, loss1)
            taken = prior[:, L.HP] - s[:, L.HP]
            ground = (s[:, L.E_CAST] == 1) | (s[:, L.E_CAST] == 2)
            self.age += running
            result = classify(ground & (loss > 0), taken > 0, other > 0, self.age >= self.horizon)
            status = torch.where(running, result, status)
            miss = miss | (running & ground & (loss + other == 0))
            if self.trace:
                logs.append(
                    torch.stack(
                        [
                            self.age,
                            tick,
                            s[:, L.X],
                            s[:, L.Y],
                            s[:, L.FACE],
                            s[:, L.GROUND],
                            s[:, L.HP],
                            dx,
                            dy,
                            hp,
                            self.slot,
                            s[:, L.E_BEGIN],
                            s[:, L.E_CAST],
                            s[:, L.E_HIT],
                            taken,
                            loss,
                            other,
                            status,
                            running.long(),
                        ],
                        1,
                    )
                )
            running = running & (status == 0)
        span = self.age - age0
        done = status != 0
        final = features(s, self.slot, old_x, span, cmd, self.codes)
        self.input = torch.where(was_running[:, None], final, self.input)
        self.finished |= done
        new_dx = target(s, self.slot)[0].abs()
        # Potential shaping uses the observed target only. No simulator-only clocks in policy.
        progress = ((old_dx - 1100).clamp_min(0) - (new_dx - 1100).clamp_min(0)).float() * 0.00013
        reward = (
            (status == SUCCESS).float()
            - 1.0 * (status == HURT)
            - 0.8 * (status == TRADE)
            - 0.75 * (status == WRONG)
        )
        reward += progress - 0.003 * span - 0.13 * miss - 0.012 * pressed
        info = dict(
            status=status,
            steps=span,
            final_observation=final,
            whiff=miss,
            case=self.index.clone(),
            issued=cmd,
            elapsed=self.age.clone(),
        )
        if self.trace:
            info["ticks"] = torch.stack(logs, 1)
        if self.auto:
            self.reset(mask=done)
        return (
            self.input,
            torch.where(was_running, reward, 0.0),
            done & (status != TIMEOUT),
            status == TIMEOUT,
            info,
        )
