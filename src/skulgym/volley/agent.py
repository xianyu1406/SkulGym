"""Public training interface with separate melee and projectile channels."""

import hashlib
import json
from pathlib import Path
import torch
from torch import nn
from .core import Volley, setup, ROOT
from .policy import Guard, features, correct
from ..mob.network import SetActor, baseline


class VolleyGym(Volley):
    def observation(self):
        primary = self.observe("near")
        urgent = self.observe("urgent")
        # Independent of action selection; a zero base is needed only for
        # constructing the unused context. No scheduled time or source ID exposed.
        projectiles, _ = features(
            self, primary, torch.zeros(self.n, device=self.device, dtype=torch.long)
        )
        return dict(
            melee=primary, urgent=urgent, projectiles=projectiles, mask=projectiles[:, :, 0].bool()
        )

    def reset(self, index=None, mask=None):
        self._reset(index, mask)
        return self.observation()

    def step(self, action):
        reward, term, trunc, info = self.advance(action)
        return self.observation(), reward, term, trunc, info


class SkulAgent53(nn.Module):
    MODES = (
        "urgent",
        "near",
        "all",
        "rule",
        "all_rule",
        "neural",
        "masked",
        "neural_hold",
        "rule_hold",
    )

    def __init__(self, mode="neural", device="cuda"):
        super().__init__()
        if mode not in self.MODES:
            raise ValueError(mode)
        self.hold = mode.endswith("_hold")
        self.mode = mode.removesuffix("_hold")
        files = json.loads((ROOT / "reports-v5.3/exam-lock.json").read_text(encoding="utf8"))[
            "files"
        ]
        for rel in (
            "reports-v5/model/agent.pt",
            "reports-v5.2/model/selected.pt",
            "reports-v5.3/model/guard.pt",
        ):
            if hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() != files[rel]:
                raise ValueError(rel)
        self.low = baseline(device)
        self.body = SetActor().to(device)
        self.body.load_state_dict(
            torch.load(
                ROOT / "reports-v5.2/model/selected.pt", map_location=device, weights_only=True
            )
        )
        self.net = Guard().to(device)
        self.net.load_state_dict(
            torch.load(ROOT / "reports-v5.3/model/guard.pt", map_location=device, weights_only=True)
        )
        self.requires_grad_(False).eval()

    @torch.no_grad()
    def forward(self, obs):
        x = obs["urgent"] if self.mode in ("urgent", "rule") else obs["melee"]
        logits = self.low(x[:, :80])
        if self.mode in ("all", "all_rule", "neural", "masked"):
            logits = logits * 0.4 + self.body(x)[0]
        base = logits.argmax(1)
        if self.mode in ("all", "urgent", "near"):
            return base
        p = obs["projectiles"] * obs["mask"][:, :, None]
        entities = x[:, 80:].reshape(len(x), -1, 28)
        flags = entities[:, :, 0] * entities[:, :, 6] * entities[:, :, 10]
        danger = torch.stack(
            [
                flags.amax(1),
                (flags * entities[:, :, 7]).amax(1),
                (flags * (entities[:, :, 2] > 0)).amax(1),
                (flags * (entities[:, :, 2] < 0)).amax(1),
            ],
            1,
        )
        onehot = x.new_zeros(len(x), 9).scatter_(1, base[:, None], 1.0)
        z = torch.cat([x[:, :12], x[:, 72:76], danger, onehot], 1)
        action = correct(self.mode, self.net, p, z, base)
        if self.hold:
            eta = p[:, :, 17].masked_fill(p[:, :, 17] <= 0, 2).amin(1) * 16
            veto = (x[:, 2] > 0) & (action >= 3) & (action <= 5) & (eta <= 5)
            action = action.masked_fill(veto, 0)
        return action
