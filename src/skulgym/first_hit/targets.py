"""Bind once at the playable gate. Never infer identity from future contacts."""

from dataclasses import dataclass

import torch

from .. import layout as L
from ..combat import policy as diagnostics


def bind_slots(s, c, scene="auto"):
    if scene == "auto":
        scene = {1: "entry", 2: "ent", 3: "ent", 4: "archer"}[c.combat]
    result = torch.full((len(s), 2), -1, dtype=torch.long, device=s.device)
    if scene == "entry":
        return result
    if scene == "archer":
        if c.combat != 4:
            raise ValueError("Expected a simulated archer")
        result[:, 0] = torch.where(s[:, L.BHP] > 0, 0, -1)
        return result
    if scene not in ("ent", "first", "mixed"):
        raise ValueError(scene)
    if c.combat not in (2, 3):
        raise ValueError("Expected two simulated actor slots")
    dx = s[:, [L.BX, L.X2]] - s[:, L.X, None]
    dy = s[:, [L.BY, L.Y2]] - s[:, L.Y, None]
    valid = s[:, [L.BHP, L.HP2]] > 0
    if c.targets == 1:
        valid[:, 1] = False
    m = (dx.float().square() + dy.float().square()).masked_fill(~valid, float("inf"))
    ids = torch.argsort(m, dim=1, stable=True)
    result = torch.where(valid.gather(1, ids), ids, -1)
    if scene == "first":
        result[:, 1] = -1
    return result


@dataclass
class SceneBinding:
    slots: torch.Tensor
    scene: str

    @classmethod
    def bind(cls, env, scene="auto"):
        return cls(bind_slots(env.state, env.config, scene), scene)

    def reset(self, env, mask):
        self.slots[mask] = bind_slots(env.state, env.config, self.scene)[mask]


def policy(env, window, binding):
    """Versioned projection over the frozen V3 diagnostic encoder."""
    x, ok = diagnostics(env, window)
    ids = binding.slots
    idx = ids.clamp_min(0).unsqueeze(-1).expand(-1, -1, 2)
    selected = x[:, 13:17].reshape(-1, 2, 2).gather(1, idx)
    valid = ok[:, 13:17].reshape(-1, 2, 2).gather(1, idx) & (ids >= 0).unsqueeze(-1)
    x[:, 13:17] = torch.where(valid, selected, 0.0).flatten(1)
    ok[:, 13:17] = valid.flatten(1)
    return x, ok
