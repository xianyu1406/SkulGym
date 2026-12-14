"""Batch of independently resettable encounters with identity-indexed history."""

import torch
from .core import Engine, prepare, CODES, L, take


def features(e, last, speed):
    s, w, a = e.s, e.w, e.entities
    mode = s[:, L.MODE]
    dash = s[:, L.DASH] > 0
    phase = torch.where(
        mode == 1,
        s[:, L.AGE] / 36,
        torch.where(mode == 2, s[:, L.AGE] / 30, torch.where(dash, (24 - s[:, L.DASH]) / 24, 0.0)),
    )
    dx = (a[:, :, 8] - s[:, L.X, None]) * 0.001
    face = a[:, :, 4]
    age = a[:, :, 2]
    wind = (age > 0) & (age <= 45)
    line = (-dx - 0.067) * face
    reach = dx * s[:, L.FACE, None]
    mask = (a[:, :, 9] > 0) & (a[:, :, 10] != 0) & (a[:, :, 12] > 0)
    obs = (
        torch.stack(
            [
                mask,
                a[:, :, 9] / 41,
                (dx / 4).clamp(-2, 2),
                (dx.abs() / 4).clamp_max(2),
                face,
                a[:, :, 3] > 0,
                wind,
                (age / 45) * wind,
                wind & (age >= 34),
                wind & (age >= 42),
                (line >= -0.6) & (line <= 1.70),
                (reach >= -1.486) & (reach <= 1.955),
            ],
            2,
        )
        * mask[:, :, None]
    )
    direction = torch.where(last < 0, 0, torch.where(last % 3 == 1, -1, (last % 3 == 2).int()))
    p = torch.stack(
        [
            s[:, L.HP] / 100,
            s[:, L.FACE],
            dash,
            s[:, L.DCD] == 0,
            mode == 1,
            mode == 2,
            phase,
            (speed / 5).clamp(-1, 1),
            direction,
            last >= 9,
            (last >= 6) & (last < 9),
            torch.zeros_like(last),
        ],
        1,
    )
    cd = s[:, L.DCD]
    aux = torch.stack((cd / 42, w[:, 0] / 24, w[:, 2] / 2, (cd > 0) & (cd <= 4)), 1)
    return p, obs, aux


def pick(rows, idx):
    return (
        rows.gather(1, idx.clamp_min(0)[:, None, None].long().expand(-1, 1, rows.size(2)))[:, 0]
        * (idx >= 0)[:, None]
    )


def encode(p, a, aux, prev, old, goals, first, second, indices):
    def block(head, actors):
        u = pick(actors, first)
        v = pick(actors, second)
        urgent = ((u[:, 9] > 0) & (u[:, 3] <= 0.525)) | ((v[:, 9] > 0) & (v[:, 3] <= 0.525))
        return torch.cat([head[:, :11], urgent[:, None], u, v], 1)

    now = block(p, a)
    past = block(prev, old)
    z = torch.stack(
        (
            now[:, 14] * now[:, 1] < 0,
            now[:, 15] < 0.4,
            now[:, 18] * now[:, 22],
            now[:, 30] * now[:, 34],
        ),
        1,
    )
    primary = indices == first[:, None]
    extra = torch.stack(
        (
            primary,
            goals,
            (old[:, :, 3] - a[:, :, 3]) * 8 * old[:, :, 0],
            primary | (indices == second[:, None]),
        ),
        2,
    )
    return torch.cat((now, past, aux, z, torch.cat((a, old, extra), 2).flatten(1)), 1)


class Mob:
    def __init__(
        self,
        cases=None,
        n=1024,
        device="cuda",
        capacity=3,
        bank=None,
        backend="warp",
        auto=True,
        horizon=720,
        seed=523,
        repeat=4,
    ):
        if bank is not None:
            capacity = (bank[1].shape[1] - 8) // 16
        e = self.engine = Engine(n, device, backend, repeat, seed, capacity=capacity)
        self.horizon = horizon
        self.n, self.device, self.auto, self.cap = n, e.device, auto, capacity
        self.bank = bank if bank is not None else prepare(cases, device, backend, capacity, seed)
        self.gen = torch.Generator(device=self.device).manual_seed(seed)
        self.codes = torch.tensor(CODES, device=self.device)
        self.columns = torch.arange(capacity, device=self.device)[None]
        self.time = torch.zeros_like(e.slots)
        self.done = self.time.bool()
        self.last = self.time.clone()
        self.speed = self.time.float()
        self.age = self.time.clone()
        self.limits = torch.full_like(self.time, horizon)
        self.harm = self.time.clone()
        self.deaths = self.time.clone()
        self.prev = torch.zeros(n, 12, device=self.device)
        self.old = torch.zeros(n, capacity, 12, device=self.device)
        self.state = [
            "time",
            "done",
            "last",
            "speed",
            "age",
            "limits",
            "harm",
            "deaths",
            "prev",
            "old",
        ]
        self._reset()

    def _reset(self, index=None, mask=None):
        if index is None:
            index = torch.randint(
                len(self.bank[0]), (self.n,), generator=self.gen, device=self.device
            )
        if mask is None:
            mask = torch.ones_like(self.done)
        self.engine.load(self.bank, index, mask)
        for name in self.state:
            if name == "limits":
                continue
            value = getattr(self, name)
            value.masked_fill_(
                mask.view(self.n, *([1] * (value.ndim - 1))), -1 if name == "last" else 0
            )

    def reset(self, index=None, mask=None):
        self._reset(index, mask)
        return self.observe()

    def save_state(self):
        return dict(
            arena=self.engine.save(),
            history={k: getattr(self, k).clone() for k in self.state},
            rng=self.gen.get_state().clone(),
        )

    def load_state(self, state, index=None):
        self.engine.load(state["arena"], index)
        for k in self.state:
            value = state["history"][k]
            getattr(self, k).copy_(value if index is None else value.index_select(0, index))
        self.gen.set_state(state["rng"])

    def parts(self):
        return features(self.engine, self.last, self.speed)

    def observe(self, arm="near", selector=None, commit=False, detail=False):
        from ..priority.env import pair_features

        e = self.engine
        p, rows, aux = self.parts()
        ref = e.entities
        alive = rows[:, :, 0] > 0
        goals = ref[:, :, 11] > 0
        dist = (ref[:, :, 8] - e.s[:, L.X, None]).abs().float()
        before = e.slots.long()
        first = before
        if arm == "nearest_live":
            d = dist.masked_fill(~(alive & goals), 1e6)
            first = torch.where(pick(rows, before)[:, 0] > 0, d.argmin(1), first)
        elif arm == "urgent":
            dist = dist - ((rows[:, :, 6] * rows[:, :, 10]) * (2000000 + rows[:, :, 7] * 1000000))
        available = alive & (self.columns != first[:, None])
        if arm in ("active", "defence"):
            available = available & goals
        second = dist.masked_fill(~available, 1e7).argmin(1).masked_fill(~available.any(1), -1)

        def pack(f, b):
            return encode(p, rows, aux, self.prev, self.old, goals, f, b, self.columns)

        if arm in ("active", "defence"):
            x = pack(first, second)
            score = selector(pair_features(x[:, :80], self.time == 0, self.age)).squeeze(2)
            swap = (second >= 0) & (x[:, 12] > 0) & (score[:, 1] > score[:, 0])
            first, second = torch.where(swap, second, first), torch.where(swap, first, second)
        if commit:
            e.slots.copy_(first)
            self.age.masked_fill_((before != first) & ~self.done, 0)
        x = pack(first, second)
        if detail:
            return x, first, second
        return x

    def advance(self, action):
        e = self.engine
        cmd = self.codes.index_select(0, action.long())
        p, a, _ = self.parts()
        active = ~self.done
        prev = e.s[:, L.X].clone()
        before = e.slots.clone()
        log = e.tick(cmd, (self.limits - self.time).clamp(0, e.repeat).masked_fill(self.done, 0))
        events = log[:, :, 17:].reshape(self.n, e.repeat, self.cap, 12)
        goals = e.entities[:, None, :, 11]
        taken = events[:, :, :, 8].sum(2)
        hit = events[:, :, :, 4]
        dealt = (hit * goals).sum((1, 2))
        kills = (events[:, :, :, 11] * goals).sum((1, 2))
        harm = taken.sum(1)
        length = log[:, :, 0].sum(1)
        misses = ((log[:, :, 7] > 0) & (hit.sum(2) == 0)).sum(1)
        dash = (log[:, :, 6] == 7).any(1)
        ask = (cmd >= 6) & (cmd <= 8)
        self.prev.copy_(torch.where(active[:, None], p, self.prev))
        self.old.copy_(torch.where(active[:, None, None], a, self.old))
        self.last.copy_(torch.where(active, cmd, self.last))
        self.age.add_(active.int()).clamp_max_(4)
        self.speed.copy_(
            torch.where(
                active, (e.s[:, L.X] - prev).float() * 0.06 / length.clamp_min(1), self.speed
            )
        )
        self.time += length.int()
        self.harm += harm.int()
        self.deaths += kills.int()
        dead = (e.s[:, L.HP] <= 0) & active
        win = (e.slots < 0) & ~dead & active
        clean = win & (self.harm == 0)
        term = dead | win
        trunc = (self.time >= self.limits) & active & ~term
        stop = term | trunc
        self.done |= stop
        reward = (
            0.09 * dealt
            + 0.8 * kills
            - 1.5 * harm
            + 6.0 * win
            + 9.0 * clean
            - 12.0 * dead
            - 7.0 * trunc
            - 0.016 * length
            - 0.45 * misses
            - 0.02 * (cmd >= 9)
            - 0.09 * ask
            - 0.25 * (ask & ~dash)
        )
        info = dict(
            log=log,
            damage=dealt,
            loss=harm,
            elapsed=length,
            miss=misses,
            won=win,
            clean=clean,
            switched=(before != e.slots) & (e.slots >= 0),
            dash=dash,
            requested=ask & active,
            kills=kills,
            total_loss=self.harm.clone(),
            age=self.time.clone(),
        )
        if self.auto:
            self._reset(mask=stop)
        return reward.masked_fill(~active, 0), term, trunc, info

    def step(self, action):
        return self.observe_after(self.advance(action))

    def observe_after(self, result):
        return (self.observe(), *result)
