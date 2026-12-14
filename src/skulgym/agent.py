"""Load the frozen first-hit actor without modifying the environment."""

from pathlib import Path

import numpy as np
import torch
from torch import nn

from .first_hit.interface import ACTIONS, FEATURES


class SkulAgent(nn.Module):
    """Inference-only actor. logits are indexed by class, act returns V3 engine codes."""

    codes: torch.Tensor

    def __init__(self, weights):
        super().__init__()
        self.pi = nn.Sequential(
            nn.Linear(len(FEATURES), 64),
            nn.Tanh(),
            nn.Linear(64, 64),
            nn.Tanh(),
            nn.Linear(64, len(ACTIONS)),
        )
        self.register_buffer("codes", torch.tensor(ACTIONS, dtype=torch.long))
        with np.load(weights, allow_pickle=False) as w, torch.no_grad():
            for i, k in enumerate((0, 2, 4)):
                layer = self.pi[k]
                if not isinstance(layer, nn.Linear) or layer.bias is None:
                    raise TypeError("unexpected actor structure")
                layer.weight.copy_(torch.from_numpy(w[f"w{i}"]))
                layer.bias.copy_(torch.from_numpy(w[f"b{i}"]))
        self.requires_grad_(False)
        self.eval()

    @classmethod
    def load(cls, weights=None, device="cpu"):
        path = (
            Path(weights)
            if weights
            else Path(__file__).resolve().parents[2] / "reports-v3.5/training/actor.npz"
        )
        return cls(path).to(device)

    def forward(self, x):
        if x.shape[-1] != len(FEATURES):
            raise ValueError("expected 14 first-hit features")
        return self.pi(x)

    def classes(self, x):
        return self(x).argmax(-1)

    def act(self, x):
        return self.codes[self.classes(x)]
