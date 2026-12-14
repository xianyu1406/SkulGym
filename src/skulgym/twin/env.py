"""A V5 episode owns both actors, including elapsed time and history across a switch."""

import torch
from .. import layout as L
from ..duel41.env import features, extras
from ..duel.signals import WIDTH
from .core import CODES, Engine, prepare


def reindex(previous, changed):
    ordered = torch.cat([previous[:, :12], previous[:, 24:36], previous[:, 12:24]], 1)
    return torch.where(changed[:, None], ordered, previous)


class Twin:
    """Public classes are 0..8, engine codes are in CODES. No action masks."""

    def __init__(
        self,
        cases,
        n,
        device="cuda",
        repeat=4,
        seed=4096,
        horizon=720,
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
        self.original = self.time.clone()
        self.first_time = self.time.clone()
        self.deaths = self.time.clone()
        self.post = self.time.clone()
        self.limits = torch.full_like(self.time, horizon)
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
        self.original.copy_(torch.where(mask, self.engine.slots, self.original))
        for state in (self.first_time, self.deaths, self.post):
            state.masked_fill_(mask, 0)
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
                    "limits",
                    "first_time",
                    "deaths",
                    "post",
                    "original",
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
        self.g.set_state(snapshot["rng"].cpu())
        for k, x in snapshot["history"].items():
            getattr(self, k).copy_(x)
        return self.obs

    def step(self, action):
        e = self.engine
        s = e.s
        cmd = self.codes.index_select(0, action)
        prior = e.slots.clone()
        px = s[:, L.X].clone()
        active = ~self.done
        budget = (self.limits - self.time).clamp(0, self.repeat).masked_fill(self.done, 0)
        log = e.tick(cmd, budget)
        elapsed = log[:, :, 0].sum(1)
        harm = log[:, :, 19] + log[:, :, 30]
        loss = harm.sum(1)
        damage = (log[:, :, 15] + log[:, :, 26]).sum(1)
        miss = ((log[:, :, 7] > 0) & (log[:, :, 15] + log[:, :, 26] == 0)).sum(1)
        changed = prior != e.slots
        for j in range(self.repeat):
            mask = log[:, j, 35]
            self.post += harm[:, j] * (self.deaths != 0)
            self.first_time.copy_(
                torch.where((mask != 0) & (self.deaths == 0), self.time + j + 1, self.first_time)
            )
            self.deaths.bitwise_or_(mask)
        self.time += elapsed.int()
        self.harms += loss.int()
        self.idle.copy_(torch.where(damage > 0, 0, self.idle + elapsed.int()))
        dead = (s[:, L.HP] <= 0) & active
        both = (self.deaths == 3) & active
        victory = both & ~dead
        clean = victory & (self.harms == 0)
        term = both | dead
        trunc = (self.time >= self.limits) & active & ~term
        stop = term | trunc
        v = (s[:, L.X] - px).float() * 0.06 / elapsed.clamp_min(1)
        f = features(e, cmd, v, self.mask)
        prev = reindex(self.obs[:, :WIDTH], changed)
        final = torch.cat((f, prev, extras(e, f)), 1)
        self.obs.copy_(torch.where(active[:, None], final, self.obs))
        self.done |= stop
        self.last.copy_(torch.where(active, cmd.int(), self.last))
        dodge = ((log[:, :, 18] + log[:, :, 29]) > 0).any(1)
        self.follow |= self.evaded & (damage > 0)
        self.evaded |= dodge
        self.hit |= damage > 0
        # No positive term for selecting, waiting, requesting a dash or inducing a counter.
        starts = (log[:, :, 6] == 7).any(1)
        reward = (
            0.09 * damage
            - 1.35 * loss
            + 6.0 * victory
            + 12.0 * clean
            - 8.0 * dead
            - 5.0 * trunc
            - 0.014 * elapsed
            - 0.52 * miss
            - 0.046 * (cmd >= 9)
            - 0.08 * ((cmd >= 6) & (cmd < 9))
            - 0.2 * ((cmd >= 6) & (cmd < 9) & ~starts)
        )
        info = dict(
            terminal=final,
            log=log,
            damage=damage,
            loss=loss,
            elapsed=elapsed,
            miss=miss,
            killed=victory,
            clean=clean,
            dead=dead,
            both=both,
            switched=changed,
            slot=e.slots.clone(),
            original=self.original.clone(),
            post=self.post.clone(),
            first=self.first_time.clone(),
            deaths=self.deaths.clone(),
            age=self.time.clone(),
            accumulated=self.harms.clone(),
            terminal_hp=s[:, [L.HP, L.BHP, L.HP2]].clone(),
        )
        if self.auto:
            self.reset(mask=stop)
        return self.obs, torch.where(active, reward, 0.0), term, trunc, info
