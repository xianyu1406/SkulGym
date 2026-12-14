"""One shared utility function; the critic pools both roles without slot labels."""

import torch
from torch import nn
import numpy as np


class Selector(nn.Module):
    def __init__(self):
        super().__init__()
        self.scorer = nn.Sequential(
            nn.Linear(52, 48), nn.Tanh(), nn.Linear(48, 32), nn.Tanh(), nn.Linear(32, 1)
        )
        self.critic = nn.Sequential(
            nn.Linear(52, 48), nn.Tanh(), nn.Linear(48, 32), nn.Tanh(), nn.Linear(32, 1)
        )

    def forward(self, x):
        return self.scorer(x).squeeze(-1), self.critic(x.mean(dim=1)).squeeze(-1)

    def export(self, path):
        data = {}
        for k, i in enumerate((0, 2, 4)):
            data["w" + str(k)] = self.scorer[i].weight.detach().cpu().numpy()
            data["b" + str(k)] = self.scorer[i].bias.detach().cpu().numpy()
        np.savez(path, **data)
