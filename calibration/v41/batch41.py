"""Device batches. Only the initial public parameter draws use a portable CPU generator."""

import numpy as np
import torch
from torch import nn
from common41 import OLD
from skulgym.duel41.core import Engine, L
from skulgym.duel41.env import Duel
from skulgym.duel.env import Duel as OldDuel
from skulgym.duel.core import Engine as OldEngine
from calibration.v4.train import FastStep


def prepare(cases, device="cuda", seed=740, old=False, backend="warp", speeds=None):
    n = len(cases)
    e = (OldEngine if old else Engine)(n, device, backend, 1, seed)
    if speeds is None:
        speeds = torch.randint(
            47, 59, (n, 2), generator=torch.Generator().manual_seed(seed), dtype=torch.int32
        )
    e.w[:, [7, 17]] = torch.as_tensor(speeds, device=device, dtype=torch.int32)
    length = max(len(r["keys"]) for r in cases)
    count = torch.tensor([len(r["keys"]) for r in cases], device=device)
    seq = (
        torch.tensor([r["keys"] + [0] * (length - len(r["keys"])) for r in cases], device=device)
        .long()
        .T
    )
    for j, key in enumerate(seq):
        e.tick(key, (count > j).int())
    e.lock()
    return e.save()


def paired(bank):
    s, w, j = bank
    return (
        s.repeat_interleave(2, 0),
        w.repeat_interleave(2, 0),
        torch.stack([j, 1 - j], 1).reshape(-1),
    )


def subset(bank, idx):
    return tuple(s.index_select(0, idx) for s in bank)


def legal(bank):
    s = bank[0]
    return (s[:, L.HP] == 100) & (s[:, L.BHP] > 0) & (s[:, L.HP2] > 0)


def features0(bank):
    s, w, j = bank
    return dict(
        cd=s[:, L.DCD],
        distance=torch.where(j == 0, s[:, L.BX], s[:, L.X2]) - s[:, L.X],
        eta=torch.stack(
            [
                torch.where((w[:, col] > 0) & (w[:, col] <= 45), 46 - w[:, col], 100)
                for col in (2, 12)
            ],
            1,
        )
        .min(1)
        .values,
    )


def mlp(output):
    return nn.Sequential(
        nn.Linear(80, 96), nn.Tanh(), nn.Linear(96, 64), nn.Tanh(), nn.Linear(64, output)
    )


class Agent(nn.Module):
    def __init__(self, base="model"):
        super().__init__()
        self.actor = mlp(9)
        self.critic = mlp(1)
        if base:
            v = torch.load(OLD / base / "agent.pt", weights_only=True, map_location="cpu")["net"]
            for k in ("actor.0.weight", "critic.0.weight"):
                v[k] = torch.nn.functional.pad(v[k], (0, 8))
            self.load_state_dict(v)

    def forward(self, x):
        return self.actor(x), self.critic(x).squeeze(-1)


def export(net, file):
    data = {}
    for j, k in enumerate((0, 2, 4)):
        for letter, attr in (("w", "weight"), ("b", "bias")):
            data[f"{letter}{j}"] = getattr(net.actor[k], attr).detach().cpu().numpy()
    np.savez(file, **data)


def loadnet(path, device="cuda"):
    net = Agent(None)
    net.load_state_dict(torch.load(path, map_location="cpu", weights_only=True)["net"])
    return net.to(device).eval()


def masked(x, enabled):
    if enabled:
        return x
    return torch.cat((x[:, :72], torch.zeros_like(x[:, 72:])), 1)


class Runner:
    def __init__(self, bank, device="cuda", old=False, n=None, auto=False, graph=True):
        self.device = device
        self.n = n or len(bank[0])
        self.bank = bank
        self.e = (OldDuel if old else Duel)(
            [], self.n, bank=bank, device=device, auto=auto, repeat=4, horizon=360
        )
        self.step = FastStep(self.e, graph and device == "cuda")
        self.ix = torch.arange(self.n, device=device)

    @torch.no_grad()
    def run(self, net, enabled=True, idx=None, forced=None, raw=False):
        e = self.e
        if idx is None:
            idx = self.ix
        obs = e.reset(idx)
        total = torch.zeros(self.n, 10, dtype=torch.long, device=self.device)
        opening = features0(subset(self.bank, idx))
        can = legal(subset(self.bank, idx))
        eta = opening["eta"]
        past = []
        logs = []
        states = []
        for t in range(90):
            if raw:
                states.append(obs.clone())
            x = obs if obs.shape[1] == 80 else torch.nn.functional.pad(obs, (0, 8))
            a = net.actor(masked(x, enabled)).argmax(1)
            if forced is not None and t < len(forced):
                a = forced[t]
            if t < 4:
                past.append(a)
            obs, _, done, timeout, m = self.step(a)
            if raw:
                logs.append(m["log"].clone())
            active = m["elapsed"] > 0
            total += torch.stack(
                [
                    m["clean"],
                    m["killed"],
                    m["loss"],
                    m["miss"],
                    m["elapsed"],
                    (a >= 6) & active,
                    ((a >= 3) & (a < 6)) & active,
                    (m["log"][:, :, 6] == 7).sum(1),
                    ((m["log"][:, :, 6] > 0) & (m["log"][:, :, 6] < 3)).sum(1),
                    (m["log"][:, :, 7] > 0).sum(1),
                ],
                1,
            )
        return dict(
            totals=total,
            keys=torch.stack(past),
            eta=eta,
            valid=can,
            log=torch.cat(logs, 1) if raw else None,
            obs=torch.stack(states, 1) if raw else None,
        )


def utility(total):
    clean, kill, harm, miss, elapsed, dr, ar, ds, at, casts = total.T
    return (
        elapsed
        + 12 * miss
        + 2 * dr
        + torch.clamp(ar - at, min=0)
        + ds
        + 500 * (1 - kill)
        + 500 * (1 - clean)
        + 20 * harm
    )


@torch.no_grad()
def exact_b1(log, bank):
    # At time zero only. A later attack with a different serial never qualifies.
    s, w, slot = bank
    best = torch.zeros_like(slot, dtype=torch.bool)
    j = torch.arange(1, log.shape[1] + 1, device=log.device)
    last = (torch.where(slot[:, None] == 0, log[:, :, 15], log[:, :, 26]).gt(0) * j).amax(1)
    onset = (log[:, :, 6] == 7) & (log[:, :, 1] >= 6) & (log[:, :, 1] <= 8)
    last_dash = (onset * j).cummax(1)[0]
    for k in (0, 1):
        start = w[:, k * 10 + 2]
        same = (
            (log[:, :, 21 + k * 11] == w[:, k * 10 + 6, None])
            & (start[:, None] > 0)
            & (start[:, None] <= 45)
        )
        cast = (
            (log[:, :, 16 + k * 11] > 0)
            & (log[:, :, 18 + k * 11] > 0)
            & (log[:, :, 17 + k * 11] > 0)
        )
        best |= (same & cast & (last_dash > 0) & (j - last_dash < 13) & (j < last[:, None])).any(1)
    return best


def validate(runner, net, enabled=True):
    r = runner.run(net, enabled, raw=True)
    total = r["totals"]
    clean, kill, harm, miss, elapsed, dr, ar, ds, at, casts = total.T
    valid = r["valid"]
    b = exact_b1(r["log"], runner.bank) & clean.bool() & valid
    t = valid & (r["eta"] <= 12) & (runner.bank[0][:, L.DCD] == 0)
    vec = (
        torch.stack(
            [
                valid,
                clean * valid,
                kill * valid,
                harm * valid,
                miss * valid,
                elapsed * valid,
                dr * valid,
                ar * valid,
                ds * valid,
                at * valid,
                casts * valid,
                t,
                t & b,
                utility(total) * valid,
            ],
            1,
        )
        .sum(0)
        .tolist()
    )
    return dict(
        zip(
            "n clean kills harm miss elapsed dash_requests attack_requests dashes starts casts ready ready_pass cost".split(),
            vec,
            strict=True,
        )
    )


def rank(d):
    return (d["clean"], d["kills"], -d["harm"], d["ready_pass"], -d["cost"])
