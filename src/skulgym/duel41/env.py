"""Persistent actor slots, fixed-length history and independent continuous duels."""

import torch

from .. import layout as L
from .core import CODES, Engine, prepare
from ..duel.signals import WIDTH


def features(e, prev, vx, mask=False):
    s, w, slot = e.s, e.w, e.slots
    mode = s[:, L.MODE]
    phase = torch.where(
        mode == 1,
        s[:, L.AGE] / 36,
        torch.where(
            mode == 2,
            s[:, L.AGE] / 30,
            torch.where(s[:, L.DASH] > 0, (24 - s[:, L.DASH]) / 24, 0.0),
        ),
    )
    dash = s[:, L.DASH] > 0
    hx = torch.where(prev < 0, 0, torch.where(prev % 3 == 1, -1, (prev % 3 == 2).int()))
    f = [
        s[:, L.HP] / 100,
        s[:, L.FACE],
        dash,
        s[:, L.DCD] == 0,
        mode == 1,
        mode == 2,
        phase,
        (vx / 5).clamp(-1, 1),
        hx,
        prev >= 9,
        (prev >= 6) & (prev <= 8),
        torch.zeros_like(slot),
    ]
    objects = []
    for index in (0, 1):
        a = w[:, index * 10 : index * 10 + 10]
        hp = s[:, L.BHP if not index else L.HP2]
        dx = (s[:, L.BX if not index else L.X2] - s[:, L.X]) * 0.001
        sign = a[:, 4]
        age = a[:, 2]
        wind = (age > 0) & (age <= 45)
        hit = a[:, 3] > 0
        line = (-dx - 0.067) * sign
        danger = (line >= -0.6) & (line <= 1.70)
        if mask:
            wind = torch.zeros_like(wind)
            hit = torch.zeros_like(hit)
            danger = torch.zeros_like(danger)
        now = wind & (age >= 42)
        f[11] = torch.maximum(f[11], (now & (dx.abs() <= 2.1) & (hp > 0)).int())
        reach = dx * s[:, L.FACE]
        rows = torch.stack(
            [
                hp > 0,
                hp / 41,
                (dx / 4).clamp(-2, 2),
                (dx.abs() / 4).clamp_max(2),
                sign,
                hit,
                wind,
                (age / 45) * wind,
                wind & (age >= 34),
                now,
                danger,
                (reach >= -1.486) & (reach <= 1.955),
            ],
            1,
        )
        objects.append(rows * (hp > 0)[:, None])
    head = torch.stack(f, 1)
    choose = (slot == 0)[:, None]
    return torch.cat(
        [head, torch.where(choose, *objects), torch.where(choose, objects[1], objects[0])], 1
    )


def summarize(trace, slots):
    def target(k):
        return torch.where(slots[:, None] == 0, trace[:, :, 11 + k], trace[:, :, 22 + k])

    valid = trace[:, :, 0]
    dealt = target(4).sum(1)
    loss = (trace[:, :, 19] + trace[:, :, 30]).sum(1)
    evades = ((trace[:, :, 18] + trace[:, :, 29]) > 0).any(1)
    casts = (trace[:, :, 16] + trace[:, :, 27]).sum(1)
    miss = ((trace[:, :, 7] > 0) & (trace[:, :, 15] + trace[:, :, 26] == 0)).sum(1)
    return valid.sum(1), dealt, loss, evades, casts, miss


class Duel:
    """Public classes are 0..8, engine codes are in CODES. No action masks."""

    def __init__(
        self,
        cases,
        n,
        device="cuda",
        repeat=4,
        seed=4096,
        horizon=360,
        backend="warp",
        auto=True,
        bank=None,
        mask=False,
    ):
        self.engine = e = Engine(n, device, backend, repeat, seed)
        self.repeat = repeat
        self.horizon = horizon
        self.device = e.device
        self.n = n
        self.auto = auto
        self.bank = bank if bank is not None else prepare(cases, device, backend, seed=seed)
        self.g = torch.Generator(device=e.device).manual_seed(seed)
        self.codes = torch.tensor(CODES, device=e.device)
        self.mask = mask
        self.time = torch.zeros(n, dtype=torch.int32, device=e.device)
        self.index = torch.zeros(n, dtype=torch.long, device=e.device)
        self.last = self.time - 1
        self.done = self.time.bool()
        self.hit = self.done.clone()
        self.evaded = self.done.clone()
        self.follow = self.done.clone()
        self.harms = self.time.clone()
        self.idle = self.time.clone()
        self.obs = torch.zeros((n, WIDTH * 2 + 8), device=e.device)
        self.reset()
        self.stage = 0

    def reset(self, index=None, mask=None):
        if index is None:
            index = torch.randint(
                len(self.bank[0]), (self.n,), generator=self.g, device=self.device
            )
        if mask is None:
            mask = torch.ones_like(self.done)
        self.engine.load(self.bank, index, mask)
        self.index.copy_(torch.where(mask, index, self.index))
        self.time.masked_fill_(mask, 0)
        self.last.masked_fill_(mask, -1)
        for v in (self.hit, self.evaded, self.follow, self.harms, self.idle, self.done):
            v.masked_fill_(mask, 0)
        f = features(self.engine, self.last, self.time, self.mask)
        self.obs[:, :WIDTH].copy_(torch.where(mask[:, None], f, self.obs[:, :WIDTH]))
        self.obs[:, WIDTH : 2 * WIDTH].masked_fill_(mask[:, None], 0.0)
        self.obs[:, 2 * WIDTH :].copy_(
            torch.where(mask[:, None], extras(self.engine, f), self.obs[:, 2 * WIDTH :])
        )
        return self.obs

    def save(self):
        return {
            "arena": self.engine.save(),
            "rng": self.g.get_state().clone(),
            "history": {
                k: getattr(self, k).clone()
                for k in (
                    "index",
                    "time",
                    "last",
                    "hit",
                    "evaded",
                    "follow",
                    "harms",
                    "idle",
                    "done",
                    "obs",
                )
            },
        }

    def load(self, snapshot):
        self.engine.load(snapshot["arena"])
        self.g.set_state(snapshot["rng"])
        for k, x in snapshot["history"].items():
            getattr(self, k).copy_(x)
        return self.obs

    def step(self, action):
        e = self.engine
        s = e.s
        cmd = self.codes.index_select(0, action)
        px = s[:, L.X].clone()
        old = self.obs[:, 15].clone()
        budget = (self.horizon - self.time).clamp(0, self.repeat).masked_fill(self.done, 0)
        log = e.tick(cmd, budget)
        elapsed, damage, loss, avoid, casts, miss = summarize(log, e.slots)
        alive = ~self.done
        self.time += elapsed.int()
        self.harms += loss.int()
        self.idle.copy_(torch.where(damage > 0, 0, self.idle + elapsed.int()))
        target_hp = torch.where(e.slots == 0, s[:, L.BHP], s[:, L.HP2])
        killed = (target_hp <= 0) & alive
        died = (s[:, L.HP] <= 0) & alive
        term = killed | died
        trunc = (self.time >= self.horizon) & alive & ~term
        stop = term | trunc
        clean = killed & (self.harms == 0)
        vx = (s[:, L.X] - px).float() * 0.06 / elapsed.clamp_min(1)
        f = features(e, cmd, vx, self.mask)
        final = torch.cat([f, self.obs[:, :WIDTH], extras(self.engine, f)], 1)
        self.obs.copy_(torch.where(alive[:, None], final, self.obs))
        self.last.copy_(torch.where(alive, cmd.int(), self.last))
        self.done |= stop
        newavoid = avoid & ~self.evaded
        newfollow = (damage > 0) & self.evaded & ~self.follow
        self.follow |= newfollow
        self.evaded |= avoid
        self.hit |= damage > 0
        # Reward health outcomes only. Pressing dash by itself is never rewarded.
        ev_w = (0.25, 3.5, 3.0, 2.5)[self.stage]
        ret_w = (0.5, 1.5, 3.0, 2.0)[self.stage]
        hit_w = (0.15, 0.07, 0.095, 0.095)[self.stage]
        hurt_w = (0.13, 0.7, 0.55, 0.48)[self.stage]
        reward = damage * hit_w - loss * hurt_w + newavoid * ev_w + newfollow * ret_w
        reward += killed * 3.0 + clean * 4.5 - died * 4.0 - trunc * 2.0
        reward += (
            ((old - 0.28).clamp_min(0) - (f[:, 15] - 0.28).clamp_min(0)) * 0.24 * (target_hp > 0)
        )
        reward -= (
            0.003 * elapsed
            + 0.095 * miss
            + 0.013 * (cmd >= 6)
            + 0.025 * (self.idle > 75)
            + 0.05 * (self.idle > 130)
        )
        info = dict(
            terminal=final,
            log=log,
            damage=damage,
            loss=loss,
            avoided=avoid,
            casts=casts,
            killed=killed,
            clean=clean,
            followed=self.follow.clone(),
            any_evade=self.evaded.clone(),
            elapsed=elapsed,
            age=self.time.clone(),
            miss=miss,
            accumulated=self.harms.clone(),
            slot=e.slots.clone(),
        )
        if self.auto:
            self.reset(mask=stop)
        return self.obs, torch.where(alive, reward, 0.0), term, trunc, info


def extras(engine, x):
    # The live bridge exposes cooldown.remainPercent. Calibration validates its
    # quantization at 1/42. Combo history comes from observed Dash starts.
    cd = engine.s[:, L.DCD].float() / 42
    window = engine.w[:, 9] / 24
    count = engine.w[:, 18] / 2
    return torch.stack(
        (
            cd,
            window,
            count,
            (cd > 0) & (cd <= 4 / 42),
            x[:, 14] * x[:, 1] < 0,
            x[:, 15] < 0.4,
            (x[:, 18] > 0) & (x[:, 22] > 0),
            (x[:, 30] > 0) & (x[:, 34] > 0),
        ),
        1,
    )
