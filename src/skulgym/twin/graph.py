"""Graph-safe version of the sealed transition. Never allocate a host index in capture."""

import torch
from .. import layout as L
from ..duel41.env import features, extras
from ..duel.signals import WIDTH
from .env import Twin, reindex


class FastTwin(Twin):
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
            terminal_hp=torch.stack((s[:, L.HP], s[:, L.BHP], s[:, L.HP2]), 1),
        )
        if self.auto:
            self.reset(mask=stop)
        return self.obs, torch.where(active, reward, 0.0), term, trunc, info
