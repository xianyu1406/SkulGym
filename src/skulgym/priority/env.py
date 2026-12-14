"""A manual change of focus is only a permutation at the existing input boundary."""

import torch
from ..twin.graph import FastTwin
from ..twin.env import reindex
from ..duel41.env import extras


def alternatives(x):
    y = torch.cat(
        (
            x[:, :12],
            x[:, 24:36],
            x[:, 12:24],
            x[:, 36:48],
            x[:, 60:72],
            x[:, 48:60],
            x[:, 72:76],
            (x[:, 26:27] * x[:, 1:2] < 0),
            x[:, 27:28] < 0.4,
            x[:, 79:80],
            x[:, 78:79],
        ),
        1,
    )
    return y


def pair_features(x, opening, age):
    """Shape [batch, 2, 52], scoring the same way for both identities."""
    rows = []
    for i, (k, o) in enumerate(((12, 24), (24, 12))):
        a = x[:, k : k + 12]
        b = x[:, o : o + 12]
        v = x[:, k + 36 : k + 48]
        w = x[:, o + 36 : o + 48]
        fields = torch.stack(
            (
                v[:, 0],
                (v[:, 3] - a[:, 3]) * 8 * v[:, 0],
                (w[:, 3] - b[:, 3]) * 8 * w[:, 0],
                a[:, 2] * x[:, 1] < 0,
                a[:, 1] <= 0.25,
                b[:, 1] <= 0.25,
                a[:, 2] * b[:, 2] < 0,
                a[:, 11] * b[:, 11],
                a[:, 6] * a[:, 10],
                b[:, 6] * b[:, 10],
                (~opening) & (i == 0),
                age.clamp(0, 4) / 4 * (~opening),
            ),
            1,
        )
        rows.append(torch.cat((x[:, :12], x[:, 72:76], a, b, fields), 1))
    return torch.stack(rows, 1)


def urgent(x):
    return (x[:, 11] > 0) | ((x[:, 20] > 0) & (x[:, 22] > 0)) | ((x[:, 32] > 0) & (x[:, 34] > 0))


def margin_for(x, opening, age, amount):
    return amount * (~opening) * (~urgent(x)) * (1 + (age < 2).float())


class Priority(FastTwin):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.age = torch.zeros_like(self.time)
        self.picked = torch.zeros_like(self.done)
        self.switches = torch.zeros_like(self.time)

    def reset(self, index=None, mask=None):
        x = super().reset(index, mask)
        if hasattr(self, "age"):
            for value in (self.age, self.picked, self.switches):
                if mask is None:
                    value.zero_()
                else:
                    value.masked_fill_(mask, 0)
        return x

    def save(self):
        state = super().save()
        state["history"].update(
            {k: getattr(self, k).clone() for k in ("picked", "age", "switches")}
        )
        return state

    def available(self):
        return (~self.done) & (~self.picked) & (self.obs[:, 12] > 0) & (self.obs[:, 24] > 0)

    def choose(self, requested):
        """Mask unavailable rows, and consume the one permitted choice before step."""
        changed = self.available() & requested.bool()
        opening = self.time == 0
        active = changed & ~opening
        self.switches += active.int()
        self.age.masked_fill_(active, 0)
        self.engine.slots.bitwise_xor_(changed.int())
        for begin in (0, 36):
            v = self.obs[:, begin : begin + 36]
            v.copy_(reindex(v, changed))
        self.obs[:, 72:].copy_(extras(self.engine, self.obs[:, :36]))
        self.original.copy_(torch.where(opening, self.engine.slots, self.original))
        self.picked.fill_(True)
        return active

    def step(self, action):
        self.age.add_((~self.done).int()).clamp_(max=4)
        self.picked.zero_()
        return super().step(action)
