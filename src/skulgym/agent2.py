"""Inference-only V4 actor. Its output is a Duel action index, not a wire command."""

import itertools
from pathlib import Path

import numpy as np
import torch
from torch import nn

from .duel.signals import CODES, WIDTH


class SkulAgent2(nn.Module):
    def __init__(self, path: str | Path, device: str = "cuda") -> None:
        super().__init__()
        sizes = (2 * WIDTH, 96, 64, len(CODES))
        layers: list[nn.Module] = []
        with np.load(path, allow_pickle=False) as data:
            for k, (i, j) in enumerate(itertools.pairwise(sizes)):
                weight = torch.from_numpy(data[f"w{k}"])
                bias = torch.from_numpy(data[f"b{k}"])
                if (
                    weight.shape != (j, i)
                    or bias.shape != (j,)
                    or weight.dtype != torch.float32
                    or bias.dtype != torch.float32
                ):
                    raise ValueError(f"Unexpected V4 layer {k} dimensions or dtype")
                if not torch.isfinite(weight).all() or not torch.isfinite(bias).all():
                    raise ValueError(f"Non-finite V4 parameters at layer {k}")
                # Loading a policy must not draw from the rollout RNG.
                layer = nn.Linear(i, j, device="meta")
                layer.load_state_dict({"weight": weight, "bias": bias}, assign=True)
                layers.append(layer)
                if k < 2:
                    layers.append(nn.Tanh())
        self.actor = nn.Sequential(*layers).requires_grad_(False).to(device).eval()
        self.eval()

    @torch.no_grad()
    def forward(self, observations: torch.Tensor) -> torch.Tensor:
        if observations.ndim != 2 or observations.shape[-1] != 2 * WIDTH:
            raise ValueError("Expected an N x 72 batch of current and previous observations")
        return self.actor(observations).argmax(dim=-1)
