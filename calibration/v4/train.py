"""Local CUDA PPO. No game, real recordings, labels or future cast times enter the network."""

import argparse
import json
import time
from pathlib import Path

import numpy as np
import torch
from design import partitions, programs, write
from torch import nn

from skulgym.duel.core import CODES, prepare
from skulgym.duel.env import Duel
from skulgym.duel.signals import FEATURES, WIDTH


class Generation2(nn.Module):
    def __init__(self):
        super().__init__()

        def mlp(outputs, gain):
            model = nn.Sequential(
                nn.Linear(2 * WIDTH, 96),
                nn.Tanh(),
                nn.Linear(96, 64),
                nn.Tanh(),
                nn.Linear(64, outputs),
            )
            for i in (0, 2, 4):
                nn.init.orthogonal_(model[i].weight, gain if i == 4 else 1.4142)
                nn.init.zeros_(model[i].bias)
            return model

        self.actor = mlp(9, 0.01)
        self.critic = mlp(1, 1.0)

    def forward(self, x):
        return self.actor(x), self.critic(x).squeeze(-1)


def serialize(net, out):
    layers = {}
    for j, k in enumerate((0, 2, 4)):
        layers[f"w{j}"] = net.actor[k].weight.detach().cpu().numpy()
        layers[f"b{j}"] = net.actor[k].bias.detach().cpu().numpy()
    np.savez(out, **layers)


def advantages(rewards, values, bootstrap, terminal, timeout, gamma, lam):
    out = torch.empty_like(rewards)
    delta = rewards + gamma * bootstrap * (1 - terminal) - values
    running = torch.zeros_like(rewards[0])
    for i in reversed(range(len(rewards))):
        running = delta[i] + (gamma * lam) * (1 - terminal[i] - timeout[i]) * running
        out[i] = running
    return out


class FastStep:
    """CUDA Graph captures a single environment transition. Arguments and outputs are stable."""

    def __init__(self, env, enabled):
        self.env = env
        self.enabled = enabled
        self.cmd = torch.zeros(env.n, dtype=torch.long, device=env.device)
        if enabled:
            self.graph = torch.cuda.CUDAGraph()

            with torch.cuda.graph(self.graph, stream=torch.cuda.current_stream()):
                self.out = env.step(self.cmd)

    def __call__(self, a):
        if not self.enabled:
            return self.env.step(a)
        self.cmd.copy_(a)
        self.graph.replay()
        return self.out


@torch.no_grad()
def validate(net, step, target_only=False):
    env = step.env
    e = env.engine
    obs = env.reset(torch.arange(env.n, device=e.device))
    K = torch.zeros(env.n, device=e.device)
    D = K.clone()
    C = K.clone()
    F = K.clone()
    R = K.clone()
    J = K.clone()
    cast_counts = K.clone()
    A = K.clone()
    hit = K.bool()
    warning = hit.clone()
    dash = hit.clone()
    escaped = hit.clone()
    follow = hit.clone()
    for _j in range((env.horizon + env.repeat - 1) // env.repeat):
        a = net.actor(obs).argmax(-1)
        active = ~env.done
        A += (a >= 6) & active
        obs, _, t, u, m = step(a)
        log = m["log"]
        slots = m["slot"]
        for k in range(env.repeat):
            tick_data = log[:, k]
            dealt = torch.where(slots == 0, tick_data[:, 15], tick_data[:, 26]) > 0
            follow |= escaped & dealt
            evaded = (
                torch.where(slots == 0, tick_data[:, 18], tick_data[:, 29])
                if target_only
                else tick_data[:, 18] + tick_data[:, 29]
            )
            escaped |= dash & (evaded > 0)
            dash |= warning & (tick_data[:, 6] == 7)
            wind = (
                (torch.where(slots == 0, tick_data[:, 13], tick_data[:, 24]) == 1)
                if target_only
                else (tick_data[:, 13] == 1) | (tick_data[:, 24] == 1)
            )
            warning |= hit & wind
            hit |= dealt
        K += m["killed"]
        C += m["clean"]
        D += m["loss"]
        F += m["followed"] & (t | u)
        R += m["avoided"]
        cast_counts += m["casts"]
        J += m["miss"]
    counts = (
        torch.stack([K, C, D, F, R, cast_counts, J, A, follow & C.bool(), env.time]).cpu().tolist()
    )
    result = {}
    for name, lo, hi in [("A", 0, 6), ("ready", 6, 10), ("fresh", 10, 14)]:
        result[name] = {
            label: sum(vals[lo:hi])
            for label, vals in zip(
                [
                    "kill",
                    "clean",
                    "loss",
                    "counter",
                    "evade",
                    "casts",
                    "miss",
                    "dash_inputs",
                    "chain",
                    "duration",
                ],
                counts,
                strict=True,
            )
        }
    return result


def select_score(d):
    a, b, c = d["A"], d["ready"], d["fresh"]
    return float(
        2 * a["clean"]
        + 2 * b["clean"]
        + 2 * c["clean"]
        + min(4, b["counter"]) * 1.5
        + 3 * c["chain"]
        + 0.5 * sum(x["kill"] for x in d.values())
        - 0.025 * sum(x["loss"] for x in d.values())
        - 0.00025 * sum(x["duration"] for x in d.values())
    )


def run(opts):
    folder = opts.out
    folder.mkdir(exist_ok=False, parents=True)
    ck = folder / "checkpoints"
    ck.mkdir()
    torch.manual_seed(opts.seed)
    torch.cuda.manual_seed_all(opts.seed)
    torch.set_float32_matmul_precision("highest")
    net = Generation2().cuda()
    opt = torch.optim.Adam(net.parameters(), eps=1e-5, lr=opts.lr, fused=True)
    N = opts.n
    H = opts.steps
    train = programs()
    valid, _ = partitions()
    bank = prepare(train, vary=True, seed=opts.seed)
    benign = [j for j, x in enumerate(train) if x["exam"] != "ready"]
    # Exclude development prefixes that already took damage. Blind episodes are never filtered.

    from skulgym import layout as L

    safe = bank[0][:, L.HP].cpu() == 100
    easy = [i for i in benign if safe[i]]
    ready = [
        i
        for i, x in enumerate(train)
        if x["exam"] == "ready"
        and safe[i]
        and x["name"].endswith(("_1", "_3", "_5", "_7", "_9", "_11"))
    ]
    full = [i for i in range(len(train)) if safe[i]]
    pools = [easy, ready * 5 + easy[:45], full + ready, full + easy * 2]
    write(
        folder / "settings.json",
        dict(
            args={k: str(v) if isinstance(v, Path) else v for k, v in vars(opts).items()},
            codes=CODES,
            features=FEATURES,
            stacks=2,
            n_prefixes=list(map(len, pools)),
            gpu=torch.cuda.get_device_name(),
            model="2x36 -> 96 tanh -> 64 tanh -> 9; independent value MLP",
            selector="validation clean kills and confirmed counters; no blind data",
            torch=str(torch.__version__),
        ),
    )
    write(folder / "prefixes.json", dict(programs=train, pools=pools))
    val = FastStep(Duel(valid, len(valid), repeat=opts.repeat, auto=False), opts.graph)
    initial = torch.cat([x.detach().flatten() for x in net.actor.parameters()])
    start = 0
    best = -1e8
    best_update = 0
    resume = None
    if opts.resume:
        resume = torch.load(opts.resume, map_location="cuda", weights_only=False)
        assert (opts.repeat, N, H) == (resume["repeat"], resume["n"], resume["steps"])
        net.load_state_dict(resume["net"])
        opt.load_state_dict(resume["optimizer"])
        start = resume["update"]
    if opts.warm:
        net.load_state_dict(torch.load(opts.warm, map_location="cuda", weights_only=True)["net"])

    def tensor(*shape, dtype=torch.float32):
        return torch.empty(H, N, *shape, device="cuda", dtype=dtype)

    x = tensor(2 * WIDTH)
    nxt = torch.empty_like(x)
    r = tensor()
    value = tensor()
    prev = tensor()
    term = tensor()
    trunc = tensor()
    ac = tensor(dtype=torch.long)
    size = N * H
    stage = -1
    torch.cuda.reset_peak_memory_stats()
    wall = 0.0
    physics = 0
    completed = 0
    for it in range(start + 1, opts.updates + 1):
        current = sum(it > n for n in opts.stages)
        if current != stage:
            stage = current
            indices = torch.tensor(pools[stage], device="cuda")
            e = Duel(
                train,
                N,
                repeat=opts.repeat,
                bank=tuple(s.index_select(0, indices) for s in bank),
                horizon=(216, 80, 252, 360)[stage],
                seed=opts.seed + stage,
            )
            e.stage = stage
            step = FastStep(e, opts.graph)
            if resume is not None:
                if resume["stage"] == stage:
                    e.load(resume["snapshot"])
                torch.cuda.set_rng_state(resume["cuda_rng"].cpu())
                resume = None
        opt.param_groups[0]["lr"] = opts.lr * (1 - 0.8 * (it - 1) / opts.updates)
        entropy_weight = 0.018 * (1 - it / opts.updates) + 0.003
        torch.cuda.synchronize()
        tic = time.perf_counter()
        counts = torch.zeros(10, device="cuda")
        with torch.no_grad():
            for j in range(H):
                x[j].copy_(e.obs)
                logits, v = net(x[j])
                actions = (logits - torch.empty_like(logits).exponential_().log()).argmax(-1)
                prev[j].copy_(logits.log_softmax(-1).gather(1, actions[:, None]).flatten())
                value[j].copy_(v)
                ac[j].copy_(actions)
                prior_hit = e.hit.clone()
                prior_evade = e.evaded.clone()
                _, reward, t, u, info = step(actions)
                if opts.target:
                    direct = torch.where(
                        info["slot"][:, None] == 0, info["log"][:, :, 18], info["log"][:, :, 29]
                    ).any(1)
                    reward = reward + 8.0 * (
                        prior_hit & ~prior_evade & direct.bool() & (info["accumulated"] == 0)
                    )
                    reward = (
                        reward
                        - 2.2 * (~prior_evade & ~direct.bool() & info["avoided"])
                        + 2.0 * (info["clean"] & info["followed"])
                    )
                if opts.response:
                    reward = reward + 3.0 * (
                        prior_hit & ~prior_evade & info["avoided"] & (info["accumulated"] == 0)
                    )
                    reward = (
                        reward
                        + 1.5 * (info["followed"] & info["clean"])
                        - 0.02 * ((actions == 0) & (info["damage"] == 0))
                    )
                nxt[j].copy_(info["terminal"])
                term[j].copy_(t)
                trunc[j].copy_(u)
                r[j].copy_(reward)
                counts += torch.stack(
                    [
                        (t | u).sum(),
                        info["killed"].sum(),
                        info["clean"].sum(),
                        info["loss"].sum(),
                        info["avoided"].sum(),
                        info["casts"].sum(),
                        info["damage"].sum(),
                        info["elapsed"].sum(),
                        (info["followed"] & (t | u)).sum(),
                        (actions >= 6).sum(),
                    ]
                ).float()
            boot = net.critic(nxt.flatten(0, 1)).reshape(H, N)
            adv = advantages(r, value, boot, term, trunc, 0.991, 0.955)
            ret = (adv + value).flatten()
            w = ((adv - adv.mean()) / (adv.std() + 1e-7)).flatten()
        stats = []
        for _ in range(opts.epochs):
            for ix in torch.randperm(size, device="cuda").split(opts.batch):
                logits, pred = net(x.flatten(0, 1)[ix])
                log = logits.log_softmax(-1)
                ratio = (log.gather(1, ac.flatten()[ix, None]).flatten() - prev.flatten()[ix]).exp()
                pol = -torch.min(w[ix] * ratio, w[ix] * ratio.clamp(0.8, 1.2)).mean()
                vf = 0.5 * (pred - ret[ix]).square().mean()
                ent = -(log.exp() * log).sum(1).mean()
                loss = pol + 0.5 * vf - entropy_weight * ent
                opt.zero_grad(set_to_none=True)
                loss.backward()
                norm = nn.utils.clip_grad_norm_(net.parameters(), 0.5)
                opt.step()
                stats.append(
                    torch.stack(
                        (loss.detach(), pol.detach(), vf.detach(), ent.detach(), norm.detach())
                    )
                )
        torch.cuda.synchronize()
        seconds = time.perf_counter() - tic
        wall += seconds
        row = dict(
            update=it,
            stage=stage,
            decisions=it * size,
            seconds=seconds,
            dps=size / seconds,
            entropy_weight=entropy_weight,
            lr=opt.param_groups[0]["lr"],
            reward=float(r.mean()),
            **dict(
                zip(
                    ("loss", "policy_loss", "value_loss", "entropy", "grad"),
                    torch.stack(stats).mean(0).tolist(),
                    strict=True,
                )
            ),
            **dict(
                zip(
                    (
                        "episodes",
                        "kills",
                        "clean",
                        "taken",
                        "evades",
                        "casts",
                        "dealt",
                        "physics",
                        "returns",
                        "dash_inputs",
                    ),
                    counts.tolist(),
                    strict=True,
                )
            ),
        )
        physics += int(row["physics"])
        completed += int(row["episodes"])
        if it == start + 1 or it % opts.every == 0 or it in opts.stages or it == opts.updates:
            result = validate(net, val, opts.target)
            rank = select_score(result)
            row.update(validation=result, score=rank)
            file = ck / f"update-{it:04d}.pt"
            torch.save(
                dict(
                    net=net.state_dict(),
                    optimizer=opt.state_dict(),
                    snapshot=e.save(),
                    cuda_rng=torch.cuda.get_rng_state(),
                    update=it,
                    stage=stage,
                    n=N,
                    steps=H,
                    repeat=opts.repeat,
                ),
                file,
            )
            if rank > best:
                best = rank
                best_update = it
                torch.save(
                    dict(net=net.state_dict(), update=it, repeat=opts.repeat, score=rank),
                    folder / "agent.pt",
                )
                serialize(net, folder / "actor.npz")
            print(
                it,
                stage,
                round(rank, 2),
                [
                    (
                        k,
                        int(v["kill"]),
                        int(v["clean"]),
                        int(v["evade"]),
                        int(v["counter"]),
                        int(v["chain"]),
                    )
                    for k, v in result.items()
                ],
                flush=True,
            )
        with (folder / "train.jsonl").open("a") as fp:
            fp.write(json.dumps(row, allow_nan=False) + "\n")
    write(
        folder / "summary.json",
        dict(
            decisions=(opts.updates - start) * size,
            seconds=wall,
            rate=(opts.updates - start) * size / wall,
            peak_mib=torch.cuda.max_memory_allocated() / 2**20,
            physics=physics,
            episodes=completed,
            changed=float(
                torch.linalg.norm(
                    initial - torch.cat([p.detach().flatten() for p in net.actor.parameters()])
                )
            ),
            chosen=best_update,
            score=best,
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=40157)
    parser.add_argument("--updates", type=int, default=168)
    parser.add_argument("--stages", type=int, nargs=3, default=[38, 75, 122])
    parser.add_argument("--steps", type=int, default=48)
    parser.add_argument("--batch", type=int, default=4096)
    parser.add_argument("--epochs", type=int, default=4)
    parser.add_argument("--every", type=int, default=8)
    parser.add_argument("--lr", type=float, default=0.0016)
    parser.add_argument("--n", type=int, default=1024)
    parser.add_argument("--repeat", type=int, choices=[2, 4], default=4)
    parser.add_argument("--graph", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--warm", type=Path)
    parser.add_argument("--response", action="store_true")
    parser.add_argument("--target", action="store_true")
    args = parser.parse_args()
    with torch.cuda.stream(torch.cuda.Stream()):
        run(args)
