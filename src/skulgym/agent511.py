"""Single-pass V5.1.1 controllers. The game and archive are never required for inference."""

import hashlib
import json
from pathlib import Path
import torch
from torch import nn
from .agent5 import SkulAgent5
from .priority.env import Priority, alternatives, pair_features
from .priority.network import Selector

MODES = (
    "active",
    "hold_active",
    "key_gate",
    "near",
    "nearest_live",
    "opening",
    "target_ft",
    "defence",
)


class SkulAgent511(nn.Module):
    """Call once at an existing 4-tick decision boundary on a Priority instance."""

    def __init__(self, root: str | Path, mode: str = "near", device: str = "cuda"):
        super().__init__()
        if mode not in MODES:
            raise ValueError(mode)
        root = Path(root)
        self.mode = mode
        old = root / "reports-v5.1/model"
        new = root / "reports-v5.1.1/model"
        low = root / "reports-v5/model/agent.pt"
        self.low = SkulAgent5(low, device)
        selector = Selector()
        path = (
            new / "target_ft.pt"
            if mode == "target_ft"
            else old / ("opening.pt" if mode == "opening" else "active.pt")
        )
        digests = json.loads((root / "reports-v5.1.1/exam-lock.json").read_text(encoding="utf8"))[
            "files"
        ]
        for f in (low, path, new / "defence.pt"):
            if (
                hashlib.sha256(f.read_bytes()).hexdigest()
                != digests[f.relative_to(root).as_posix()]
            ):
                raise ValueError("unexpected weights: " + f.name)
        selector.load_state_dict(torch.load(path, map_location="cpu", weights_only=True)["net"])
        self.scorer = selector.scorer
        self.head = nn.Sequential(
            nn.Linear(80, 48), nn.Tanh(), nn.Linear(48, 32), nn.Tanh(), nn.Linear(32, 4)
        )
        self.head.load_state_dict(
            torch.load(new / "defence.pt", map_location="cpu", weights_only=True)["net"]
        )
        self.requires_grad_(False).eval().to(device)

    @torch.no_grad()
    def select(self, env: Priority):
        x = env.obs
        opening = env.time == 0
        allowed = env.available()
        if self.mode in ("near", "nearest_live"):
            scores = torch.stack([-x[:, 15], -x[:, 27]], dim=1)
        else:
            scores = self.scorer(pair_features(x, opening, env.age)).squeeze(-1)
        requested = allowed & (scores[:, 1] > scores[:, 0])
        vote = requested
        if self.mode in ("hold_active", "opening", "near"):
            vote = requested & opening
        if self.mode == "key_gate":
            keep = self.low(x)
            other = self.low(alternatives(x))
            vote = requested & (opening | (keep != other))
        active = env.choose(vote)
        low = self.low(env.obs)
        choice = low
        if self.mode == "defence":
            z = env.obs
            mask = (
                (z[:, 72] > 0)
                & (z[:, 2] == 0)
                & (z[:, 4] == 0)
                & (z[:, 5] == 0)
                & (z[:, 12] > 0)
                & (z[:, 24] > 0)
                & (((z[:, 18] > 0) & (z[:, 15] < 0.62)) | ((z[:, 30] > 0) & (z[:, 27] < 0.62)))
            )
            decision = self.head(z).argmax(1)
            choice = torch.where(mask & (decision > 0), decision - 1, low)
        return choice, dict(
            active=active, veto=requested & ~vote, changed=choice != low, scores=scores
        )

    def forward(self, env: Priority):
        return self.select(env)[0]
