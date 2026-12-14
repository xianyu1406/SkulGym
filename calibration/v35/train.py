"""CUDA-only on-policy PPO. Real records are not inputs to this process."""

import argparse
import json
import math
import time
from pathlib import Path

import numpy as np
import torch
from plan import HELD, VALID, make
from torch import nn

from skulgym.first_hit.interface import ACTIONS, FEATURES, numpy_policy
from skulgym.first_hit.task import FirstHit


def write(p, obj):
    p.write_text(
        json.dumps(obj, indent=2, ensure_ascii=False, allow_nan=False),
        encoding="utf8",
        newline="\n",
    )


def training_cases():
    # Exclude every validation and test net displacement, even alternate prefixes.
    excluded = {c["net"] for c in HELD + VALID}
    return [
        make(n, r)
        for n in range(-18, 57)
        if n not in excluded
        for r in ((0, 1, 3) if 1 <= n <= 47 else (0,))
    ]


class Agent(nn.Module):
    def __init__(self, width=64):
        super().__init__()

        def mlp(out, gain):
            net = nn.Sequential(
                nn.Linear(len(FEATURES), width, device="cuda"),
                nn.Tanh(),
                nn.Linear(width, width, device="cuda"),
                nn.Tanh(),
                nn.Linear(width, out, device="cuda"),
            )
            for k in (0, 2, 4):
                nn.init.orthogonal_(net[k].weight, gain if k == 4 else math.sqrt(2))
                nn.init.zeros_(net[k].bias)
            return net

        self.pi = mlp(len(ACTIONS), 0.01)
        self.v = mlp(1, 1.0)

    def forward(self, x):
        return self.pi(x), self.v(x).flatten()


def save(model, f, meta):
    torch.save(dict(model=model.state_dict(), meta=meta), f / "agent.pt")
    a = {}
    for i, k in enumerate((0, 2, 4)):
        a[f"w{i}"] = model.pi[k].weight.detach().cpu().numpy()
        a[f"b{i}"] = model.pi[k].bias.detach().cpu().numpy()
    np.savez(f / "actor.npz", **a)


@torch.no_grad()
def validate(model, e):
    obs = e.reset(torch.arange(e.n, device="cuda"))
    status = torch.zeros_like(e.age)
    misses = torch.zeros_like(e.age)
    attempted = torch.zeros_like(e.age)
    first = torch.full_like(e.age, 97)
    for k in range(24):
        a = model.pi(obs).argmax(-1)
        live = status == 0
        first = torch.where(live & (a >= 3) & (first == 97), 4 * k + 1, first)
        attempted += live & (a >= 3)
        obs, _, _, _, info = e.step(a)
        misses += info["whiff"]
        status += info["status"]
    return dict(
        valid_success=float((status == 1).float().mean()),
        valid_steps=float(e.age.float().mean()),
        valid_whiff=float((misses > 0).float().mean()),
        valid_press=float(attempted.float().mean()),
        valid_first=first.tolist(),
        valid_outcomes=status.tolist(),
    )


def run(a):
    f = a.out
    f.mkdir(exist_ok=False, parents=True)
    torch.manual_seed(a.seed)
    torch.cuda.manual_seed_all(a.seed)
    torch.set_float32_matmul_precision("highest")
    cases = training_cases()
    write(f / "starts.json", cases)
    e = FirstHit(cases, n=a.n, device="cuda", seed=a.seed)
    val = FirstHit(VALID, n=len(VALID), auto=False, device="cuda")
    model = Agent()
    opt = torch.optim.Adam(model.parameters(), lr=a.lr, eps=1e-5, fused=True)
    horizon = a.rollout
    params = dict(
        seed=a.seed,
        n=a.n,
        rollout=horizon,
        updates=a.updates,
        epochs=a.epochs,
        batch=a.batch,
        lr=a.lr,
        gamma=0.97,
        gae=0.95,
        clip=0.20,
        features=FEATURES,
        actions=ACTIONS,
        network="separate 64x64 tanh actor and critic",
        gpu=torch.cuda.get_device_name(),
        torch=str(torch.__version__),
        rule_hash=e.env.rule_hash,
        starts=len(cases),
        training_device=str(next(model.parameters()).device),
        shuffle="GPU",
        selection="validation only: strict wins, then no whiffs, then fewer attack requests and shorter mean episode",
    )
    write(f / "parameters.json", params)
    size = horizon * a.n

    def store(*shape, dtype=torch.float32):
        return torch.empty(horizon, a.n, *shape, device="cuda", dtype=dtype)

    o = store(len(FEATURES))
    av = store(dtype=torch.long)
    lp = store()
    v = store()
    rw = store()
    done = store()
    boot = store()
    outcomes = store(dtype=torch.long)
    adv = store()
    miss = store()
    final = store(len(FEATURES))
    timeouts = store()
    elapsed = store()
    probe = e.input.clone()
    before = torch.cat([p.detach().flatten() for p in model.pi.parameters()]).clone()
    initial = model.pi(probe).detach()
    base = validate(model, val)
    write(f / "initial.json", base)
    obs = e.input
    torch.cuda.reset_peak_memory_stats()
    total_time = 0.0
    best = None
    best_update = 0
    log = []
    for update in range(1, a.updates + 1):
        torch.cuda.synchronize()
        tic = time.perf_counter()
        opt.param_groups[0]["lr"] = a.lr * (1 - 0.85 * (update - 1) / a.updates)
        ent_coef = 0.019 * (1 - (update - 1) / a.updates) + 0.002
        with torch.no_grad():
            for j in range(horizon):
                o[j].copy_(obs)
                logits, value = model(obs)
                # Exact categorical sample via the exponential race.
                ac = (logits - torch.empty_like(logits).exponential_().log()).argmax(-1)
                av[j].copy_(ac)
                lp[j].copy_(logits.log_softmax(-1).gather(1, ac[:, None]).flatten())
                v[j].copy_(value)
                obs, reward, t, u, info = e.step(ac)
                final[j].copy_(info["final_observation"])
                rw[j].copy_(reward)
                done[j].copy_(t | u)
                timeouts[j].copy_(u)
                miss[j].copy_(info["whiff"])
                outcomes[j].copy_(info["status"])
                elapsed[j].copy_(info["steps"])
            # Compute next values on actual last states, never from auto-reset rows.
            boot.copy_(model.v(final.reshape(size, -1)).reshape(horizon, a.n))
            boot.mul_(1 - done + timeouts)
            gae = torch.zeros_like(boot[0])
            for j in reversed(range(horizon)):
                delta = rw[j] + 0.97 * boot[j] - v[j]
                gae = delta + 0.97 * 0.95 * (1 - done[j]) * gae
                adv[j].copy_(gae)
            returns = (adv + v).flatten()
            weights = (adv.flatten() - adv.mean()) / (adv.std() + 1e-8)
        summaries = []
        for _ in range(a.epochs):
            idx = torch.randperm(size, device="cuda")
            for batch in idx.split(a.batch):
                logits, val_hat = model(o.flatten(0, 1).index_select(0, batch))
                ls = logits.log_softmax(dim=-1)
                newp = ls.gather(1, av.flatten()[batch, None]).flatten()
                logratio = newp - lp.flatten()[batch]
                ratio = logratio.exp()
                advantage = weights[batch]
                policy_loss = -torch.min(
                    ratio * advantage, ratio.clamp(0.8, 1.2) * advantage
                ).mean()
                entropy = -(ls.exp() * ls).sum(-1).mean()
                critic = 0.5 * (val_hat - returns[batch]).square().mean()
                loss = policy_loss + 0.5 * critic - ent_coef * entropy
                opt.zero_grad(set_to_none=True)
                loss.backward()
                grad = nn.utils.clip_grad_norm_(model.parameters(), 0.5)
                opt.step()
                summaries.append(
                    torch.stack(
                        (
                            loss.detach(),
                            policy_loss.detach(),
                            critic.detach(),
                            entropy.detach(),
                            ((ratio - 1) - logratio).mean().detach(),
                            ((ratio - 1).abs() > 0.2).float().mean(),
                            grad.detach(),
                        )
                    )
                )
        torch.cuda.synchronize()
        seconds = time.perf_counter() - tic
        total_time += seconds
        losses = torch.stack(summaries).mean(0).cpu().tolist()
        assert all(math.isfinite(x) for x in losses)
        episodes = int(done.sum())
        row = dict(
            update=update,
            steps=update * size,
            episodes=episodes,
            wins=int((outcomes == 1).sum()),
            reward=float(rw.mean()),
            whiffs=int(miss.sum()),
            physics=int(elapsed.sum()),
            seconds=seconds,
            decisions_s=size / seconds,
            lr=opt.param_groups[0]["lr"],
            **dict(
                zip(
                    ("loss", "policy", "value", "entropy", "kl", "clipfrac", "grad"),
                    losses,
                    strict=True,
                )
            ),
        )
        row["success"] = row["wins"] / max(episodes, 1)
        if update == 1 or update % a.interval == 0 or update == a.updates:
            result = validate(model, val)
            score = (
                round(result["valid_success"], 5),
                -result["valid_whiff"],
                -result["valid_press"],
                -result["valid_steps"],
            )
            if best is None or score > best:
                best = score
                best_update = update
                save(model, f, dict(update=update, **result, **params))
                write(f / "chosen.json", dict(update=update, **result))
            row.update(result)
            print(
                update,
                row["steps"],
                round(row["success"], 4),
                round(row["entropy"], 3),
                result["valid_success"],
                result["valid_first"],
                best_update,
                flush=True,
            )
        log.append(row)
        with (f / "learning.jsonl").open("a", encoding="utf8") as fp:
            fp.write(json.dumps(row, allow_nan=False) + "\n")
    actor = torch.cat([p.detach().flatten() for p in model.pi.parameters()])
    change = float(torch.linalg.norm(actor - before))
    changes = int((model.pi(probe).detach().argmax(-1) != initial.argmax(-1)).sum())
    checkpoint = torch.load(f / "agent.pt", map_location="cuda", weights_only=True)
    model.load_state_dict(checkpoint["model"])
    with torch.no_grad():
        gpu = model.pi(probe).cpu().numpy()
    with np.load(f / "actor.npz", allow_pickle=False) as w:
        online = numpy_policy(w, probe.cpu().numpy())
    matches = int((gpu.argmax(-1) == online.argmax(-1)).sum())
    assert change > 0 and np.allclose(gpu, online, atol=2e-5)
    report = dict(
        total_steps=size * a.updates,
        seconds=total_time,
        decisions_s=size * a.updates / total_time,
        peak_mib=torch.cuda.max_memory_allocated() / 2**20,
        episodes=sum(r["episodes"] for r in log),
        total_physics=sum(r["physics"] for r in log),
        selected=best_update,
        pi_weight_delta=change,
        changed_probe_actions=changes,
        peak_logit_error=float(abs(gpu - online).max()),
        reload_argmax_matches=matches,
        probe_n=a.n,
    )
    write(f / "summary.json", report)
    print(report, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--n", type=int, default=1024)
    p.add_argument("--updates", type=int, default=96)
    p.add_argument("--rollout", type=int, default=32)
    p.add_argument("--epochs", type=int, default=4)
    p.add_argument("--batch", type=int, default=4096)
    p.add_argument("--seed", type=int, default=350121)
    p.add_argument("--lr", type=float, default=0.002)
    p.add_argument("--interval", type=int, default=6)
    run(p.parse_args())
