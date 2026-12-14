"""Frozen target selector paired with the V5 combat actor."""

import hashlib
import json
from pathlib import Path

import torch
from torch import nn

from ..agent5 import SkulAgent5
from .env import Priority, pair_features, margin_for
from .network import Selector


class SkulAgent51(nn.Module):
    """Consumes a Priority environment. select() reorders the observation exactly once."""

    def __init__(self, root: str | Path, device="cuda", mode="active"):
        super().__init__()
        if mode not in ("opening", "active"):
            raise ValueError(mode)
        root = Path(root)
        spec = json.loads((root / "reports-v5.1/freeze.json").read_text(encoding="utf8"))
        combat = root / "reports-v5/model/agent.pt"
        high = root / f"reports-v5.1/model/{mode}.pt"
        for file in (combat, high):
            if (
                hashlib.sha256(file.read_bytes()).hexdigest()
                != spec["files"][file.relative_to(root).as_posix()]
            ):
                raise ValueError("Invalid frozen model: " + file.name)
        self.mode = mode
        self.combat = SkulAgent5(combat, device=device)
        selector = Selector()
        selector.load_state_dict(torch.load(high, weights_only=True, map_location="cpu")["net"])
        self.scorer = selector.scorer.to(device)
        self.margin = json.loads((high.parent / "contract.json").read_text(encoding="utf8"))[
            "margin"
        ]
        self.requires_grad_(False).eval()

    @torch.no_grad()
    def select(self, env: Priority):
        x = env.obs
        is_open = env.time == 0
        z = self.scorer(pair_features(x, is_open, env.age)).squeeze(-1)
        switch = z[:, 1] > z[:, 0] + margin_for(x, is_open, env.age, self.margin)
        if self.mode == "opening":
            switch &= is_open
        active = env.choose(switch)
        return self.combat(env.obs), active, z

    def forward(self, env: Priority):
        return self.select(env)[0]
