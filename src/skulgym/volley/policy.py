"""The gate and policy depend only on the observed player and visible projectile rows."""

import torch
from torch import nn
from torch.nn import functional as F
from .. import layout as L


def features(env, x, base):
    e = env.engine
    s = e.s
    a = e.shots
    live = (a[:, :, 0] != 0) & (a[:, :, 7] != 0)
    dx = (a[:, :, 2] - (s[:, L.X, None] - 67) * 100) / 100000.0
    dy = (a[:, :, 3] - s[:, L.Y, None] * 100) / 100000.0
    vx = a[:, :, 4] / 100000.0
    vy = a[:, :, 5] / 100000.0
    trend = (env.speed[:, None] / 60).clamp(-0.3, 0.3)

    # Intersect 1..16 integer steps with the two independent swept intervals.
    def interval(offset, vel, bound):
        v = vel.abs().clamp_min(1e-8)
        direction = torch.where(vel < 0, -1.0, 1.0)
        center = -offset * direction
        return (center - bound) / v, (center + bound) / v

    t0, t1 = interval(dy - 0.426959, vy, 0.726959)

    def eta(v):
        l, r = interval(dx, v, 0.567568)
        low = torch.maximum(l, t0).clamp_min(1).ceil()
        high = torch.minimum(r, t1).clamp_max(16)
        return torch.where((low <= high) & live, low, 0.0)

    idle = eta(vx)
    move = eta(vx - trend)
    left = eta(vx + 1 / 12)
    right = eta(vx - 1 / 12)
    near = torch.where(
        (idle > 0) & (move > 0), torch.minimum(idle, move), torch.maximum(idle, move)
    )
    p = (
        torch.stack(
            [
                live,
                dx / 4,
                dy / 4,
                vx / 0.15,
                vy / 0.15,
                (vx - trend) / 0.30,
                torch.maximum(-dy, dy - 0.853918).relu(),
                idle > 0,
                idle / 16,
                move > 0,
                move / 16,
                left > 0,
                left / 16,
                right > 0,
                right / 16,
                (left == 0) | (right == 0),
                (vx.abs() + vy.abs()) > 1e-7,
                near / 16,
            ],
            2,
        )
        * live[:, :, None]
    )
    ent = x[:, 80:].reshape(len(x), -1, 28)
    flags = ent[:, :, 0] * ent[:, :, 6] * ent[:, :, 10]
    warn = torch.stack(
        [
            flags.amax(1),
            (flags * ent[:, :, 7]).amax(1),
            (flags * (ent[:, :, 2] > 0)).amax(1),
            (flags * (ent[:, :, 2] < 0)).amax(1),
        ],
        1,
    )
    onehot = x.new_zeros(len(x), 9).scatter_(1, base[:, None], 1.0)
    z = torch.cat([x[:, :12], x[:, 72:76], warn, onehot], 1)
    return p, z


def rule(p, z):
    t = p[:, :, 17]
    a = t.masked_fill(t <= 0, 2.0).amin(1) * 16
    l = p[:, :, 11].amax(1) == 0
    r = p[:, :, 13].amax(1) == 0
    side = (p[:, :, 3] * (t > 0)).sum(1)
    key = torch.where(
        l ^ r, torch.where(l, 2, 3), torch.where(l & r & (a <= 8), torch.where(side > 0, 2, 3), 0)
    )
    key.masked_fill_((z[:, 17] >= 0.78) & (a > 7), 0)
    return torch.where((z[:, 3] > 0) & (a <= 10), 1, key).masked_fill((a > 16) | (z[:, 2] > 0), 0)


def resolve(decision, base, z):
    allowed = (z[:, 2] == 0) & (decision > 0) & ((decision != 1) | (z[:, 3] > 0))
    v = torch.where(decision == 1, 6, torch.where(decision == 4, 0, decision - 1))
    return torch.where(allowed, v, base).long()


class Guard(nn.Module):
    def __init__(self):
        super().__init__()
        self.proj = nn.Sequential(nn.Linear(18, 24), nn.Tanh(), nn.Linear(24, 16), nn.Tanh())
        self.body = nn.Sequential(nn.Linear(61, 48), nn.Tanh(), nn.Linear(48, 32), nn.Tanh())
        self.head = nn.Linear(32, 5)
        self.value = nn.Linear(32, 1)

    def forward(self, p, z):
        code = self.proj(p) * p[:, :, :1]
        h = self.body(torch.cat([code.sum(1), code.amax(1), z], 1))
        return self.head(h), self.value(h).flatten()

    def export(self, path):
        import numpy as np

        np.savez(
            path,
            **{
                k: v.detach().cpu().numpy()
                for k, v in self.state_dict().items()
                if not k.startswith("value.")
            },
        )


def correct(arm, net, p, z, base):
    if arm in ("rule", "all_rule"):
        return resolve(rule(p, z), base, z)
    if arm in ("neural", "masked"):
        if arm == "masked":
            p = torch.zeros_like(p)
        choice = net(p, z)[0].argmax(1)
        return resolve(choice.masked_fill(p[:, :, 17].amax(1) == 0, 0), base, z)
    return base
