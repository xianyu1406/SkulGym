"""Shared entity encoder and residual actor-critic with a frozen V5 prior."""

from pathlib import Path
import numpy as np
import torch
from torch import nn
from ..agent5 import SkulAgent5
from ..priority.network import Selector

ROOT = Path(__file__).resolve().parents[3]


def baseline(device):
    a = SkulAgent5(ROOT / "reports-v5/model/agent.pt", device).actor
    assert not a[0].weight[:, 72:].any()
    return a


def historical(device):
    hi = Selector()
    hi.load_state_dict(
        torch.load(ROOT / "reports-v5.1/model/active.pt", map_location="cpu", weights_only=True)[
            "net"
        ]
    )
    move = nn.Sequential(
        nn.Linear(80, 48), nn.Tanh(), nn.Linear(48, 32), nn.Tanh(), nn.Linear(32, 4)
    )
    move.load_state_dict(
        torch.load(ROOT / "reports-v5.1.1/model/defence.pt", map_location="cpu", weights_only=True)[
            "net"
        ]
    )
    return hi.scorer.requires_grad_(False).to(device), move.requires_grad_(False).to(device)


class SetActor(nn.Module):
    def __init__(self):
        super().__init__()
        self.enc = nn.Sequential(nn.Linear(27, 32), nn.Tanh(), nn.Linear(32, 24), nn.Tanh())
        self.body = nn.Sequential(nn.Linear(152, 96), nn.Tanh(), nn.Linear(96, 64), nn.Tanh())
        self.actor = nn.Linear(64, 9)
        self.critic = nn.Linear(64, 1)
        nn.init.zeros_(self.actor.weight)
        nn.init.zeros_(self.actor.bias)

    def forward(self, x, masked=False):
        # Column 27 only serves the deliberately blinded ablation.
        entities = x[:, 80:].reshape(len(x), -1, 28)
        mask = entities[:, :, 0:1]
        if masked:
            mask = mask * entities[:, :, 27:]
        enc = self.enc(entities[:, :, :27]) * mask
        owner = entities[:, :, 24:25]
        rest = enc * (1 - owner)
        state = self.body(
            torch.cat((x[:, :80], (enc * owner).sum(1), rest.sum(1), rest.amax(1)), 1)
        )
        return self.actor(state), self.critic(state).squeeze(-1)

    def export(self, path):
        np.savez(
            path,
            **{
                k: v.detach().cpu().numpy()
                for k, v in self.state_dict().items()
                if not k.startswith("critic.")
            },
        )


def decide(env, actor, arm="near", net=None, legacy=(None, None)):
    selector, move = legacy
    x, first, second = env.observe(arm, selector, commit=True, detail=True)
    scores = actor(x[:, :80])
    if arm in ("all", "masked"):
        scores = 0.4 * scores + net(x, arm == "masked")[0]
    a = scores.argmax(1)
    if arm == "defence":
        r = move(x[:, :80]).argmax(1)
        ok = (
            (x[:, 72] > 0)
            & (x[:, 2] == 0)
            & (x[:, 4] == 0)
            & (x[:, 5] == 0)
            & (x[:, 12] > 0)
            & (x[:, 24] > 0)
            & (((x[:, 18] > 0) & (x[:, 15] < 0.62)) | ((x[:, 30] > 0) & (x[:, 27] < 0.62)))
        )
        a = torch.where(ok & (r > 0), r - 1, a)
    return a, first, second, x
