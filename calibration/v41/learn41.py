"""Matched-budget supervised warm start and PPO. No game or blind trajectory input."""

import argparse, json, time
from pathlib import Path
import numpy as np
import torch
from torch.nn import functional as F
from common41 import OUT, CFG, write, read, sha
from batch41 import Agent, Runner, prepare, paired, legal, subset, validate, rank, masked, export
from calibration.v4.train import advantages

VARIANTS = ("safe", "course", "original", "noextra", "nobc")
SEEDS = (8171, 2179, 6211)


class Objective:
    """Bonus only on recovery from the opening instance of a visible, actionable wind-up."""

    def __init__(self, runner, variant):
        self.variant = variant
        self.e = runner.e
        self.w = runner.bank[1]
        self.s = runner.bank[0]
        self.seen = torch.zeros(runner.n, dtype=torch.bool, device="cuda")
        self.returned = self.seen.clone()
        self.last = torch.zeros(runner.n, device="cuda", dtype=torch.int32) - 99
        self.track = variant == "course"

    def prior(self):
        self.pos = self.e.obs[:, 15].clone()
        if self.track:
            self.idx = self.e.index.clone()
            self.t = self.e.time.clone()
        if self.variant == "original":
            self.h = self.e.hit.clone()
            self.a = self.e.evaded.clone()

    def __call__(self, act, old, done, m, course):
        log = m["log"]
        if self.variant == "original":
            direct = torch.where(m["slot"][:, None] == 0, log[:, :, 18], log[:, :, 29]).any(1)
            return (
                old
                + 8 * (self.h & ~self.a & direct & (m["accumulated"] == 0))
                - 2.2 * (~self.a & ~direct & m["avoided"])
                + 2 * (m["clean"] & m["followed"])
            )
        attack = (act >= 3) & (act < 6)
        dash = act >= 6
        actual = (log[:, :, 6] == 7).any(1)
        false_dash = dash & ~actual
        # Dense, bounded speed incentives with no payment for presenting the enemy an opportunity.
        reward = (
            m["damage"] * 0.11
            - m["loss"] * 1.2
            + 5 * m["killed"]
            + 11 * m["clean"]
            - 4 * (done & ~m["killed"])
            - 0.015 * m["elapsed"]
            - 0.55 * m["miss"]
            - 0.043 * attack
            - 0.075 * dash
            - 0.19 * false_dash
            - 0.045 * actual
        )
        reward += (
            0.22
            * ((self.pos - 0.27).clamp_min(0) - (m["terminal"][:, 15] - 0.27).clamp_min(0))
            * (~done)
        )
        if self.track:
            base = self.w.index_select(0, self.idx)
            age = base[:, [2, 12]]
            initial = (age >= 34) & (age <= 45)
            serial = base[:, [6, 16]]
            fresh = self.t == 0
            self.seen &= ~fresh
            self.returned &= ~fresh
            self.last.masked_fill_(fresh, -99)
            # Four physical ticks in chronological order, never allow a simultaneous hit to count as a follow-up.
            for k in range(4):
                r = log[:, k]
                frame = self.t + k + 1
                self.last = torch.where(
                    (r[:, 6] == 7) & (r[:, 1] >= 6) & (r[:, 1] <= 8), frame, self.last
                )
                dealt = torch.where(m["slot"] == 0, r[:, 15], r[:, 26])
                self.returned |= self.seen & (dealt > 0)
                match = (
                    initial
                    & (serial == r[:, [21, 32]])
                    & (r[:, [16, 27]] > 0)
                    & (r[:, [17, 28]] > 0)
                    & (r[:, [18, 29]] > 0)
                )
                self.seen |= match.any(1) & (frame - self.last < 13)
            if course:
                reward += 2.2 * (self.returned & m["clean"])
        return reward


def train_one(folder, variant, seed, banks, valid, demo, updates=48, every=8):
    folder.mkdir(parents=True, exist_ok=False)
    ck = folder / "checkpoints"
    ck.mkdir()
    n = 1024
    h = 48
    size = n * h
    epochs = 3
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    extra = variant != "noextra"
    net = Agent().cuda()
    cfg = dict(
        variant=variant,
        seed=seed,
        updates=updates,
        every=every,
        extra=extra,
        n=n,
        h=h,
        epochs=epochs,
        batch=4096,
        warm="reports-v4/model/agent.pt",
        lr=0.00065,
        bc_steps=0 if variant == "nobc" else 48,
        gamma=0.991,
        lam=0.955,
        repeat=4,
        gpu=torch.cuda.get_device_name(),
        torch=str(torch.__version__),
        teacher=sha(OUT / "teacher/demos.npz"),
        train=sha(CFG / "train.json"),
        validation=sha(CFG / "validation.json"),
    )
    write(folder / "settings.json", cfg)
    x_demo, y_demo = demo
    net.train()
    bc = torch.optim.Adam(net.actor.parameters(), lr=0.0005, fused=True)
    token = torch.Generator(device="cuda").manual_seed(seed + 19)
    with (folder / "imitation.jsonl").open("w") as f:
        for i in range(cfg["bc_steps"]):
            ix = torch.randint(len(x_demo), (512,), device="cuda", generator=token)
            logits = net.actor(masked(x_demo[ix], extra))
            loss = F.cross_entropy(logits, y_demo[ix])
            bc.zero_grad(set_to_none=True)
            loss.backward()
            bc.step()
            f.write(
                json.dumps(
                    dict(
                        step=i + 1,
                        loss=loss.item(),
                        match=(logits.argmax(1) == y_demo[ix]).float().mean().item(),
                    )
                )
                + "\n"
            )
    # Policy seeds and initial simulator stream are matched across ablations.
    torch.manual_seed(seed + 1)
    opt = torch.optim.Adam(net.parameters(), lr=cfg["lr"], eps=1e-5, fused=True)
    engine = Runner(banks, n=n, auto=True)
    env = engine.e
    env.stage = 3
    env.g.manual_seed(seed + 17)
    env.reset()
    objective = Objective(engine, variant)
    x = torch.empty(h, n, 80, device="cuda")
    nxt = torch.empty_like(x)
    v, rew, lp, term, trunc = [torch.empty(h, n, device="cuda") for _ in range(5)]
    acts = torch.empty((h, n), device="cuda", dtype=torch.long)
    initial = validate(valid, net, extra)
    write(folder / "post-bc.json", initial)
    torch.cuda.reset_peak_memory_stats()
    best = None
    wall = 0
    physics = 0
    for it in range(1, updates + 1):
        opt.param_groups[0]["lr"] = cfg["lr"] * (1 - 0.75 * (it - 1) / updates)
        torch.cuda.synchronize()
        start = time.perf_counter()
        tally = torch.zeros(8, device="cuda")
        with torch.no_grad():
            for j in range(h):
                x[j].copy_(masked(env.obs, extra))
                logits, val = net(x[j])
                a = (logits - torch.empty_like(logits).exponential_().log()).argmax(1)
                lp[j].copy_(logits.log_softmax(1).gather(1, a[:, None]).squeeze(1))
                v[j].copy_(val)
                acts[j].copy_(a)
                objective.prior()
                _, old, t, u, m = engine.step(a)
                reward = objective(a, old, t | u, m, it <= updates // 2)
                rew[j].copy_(reward)
                nxt[j].copy_(masked(m["terminal"], extra))
                term[j].copy_(t)
                trunc[j].copy_(u)
                tally += torch.stack(
                    [
                        (t | u).sum(),
                        m["killed"].sum(),
                        m["clean"].sum(),
                        m["loss"].sum(),
                        m["miss"].sum(),
                        m["elapsed"].sum(),
                        (a >= 6).sum(),
                        (m["log"][:, :, 6] == 7).sum(),
                    ]
                )
            boot = net.critic(nxt.flatten(0, 1)).view(h, n)
            adv = advantages(rew, v, boot, term, trunc, 0.991, 0.955)
            ret = (v + adv).flatten()
            weights = ((adv - adv.mean()) / (adv.std() + 1e-7)).flatten()
        stats = []
        for _ in range(epochs):
            for idx in torch.randperm(size, device="cuda").split(4096):
                logits, value = net(x.flatten(0, 1)[idx])
                log = logits.log_softmax(-1)
                ratio = (
                    log.gather(1, acts.flatten()[idx, None]).flatten() - lp.flatten()[idx]
                ).exp()
                p = -torch.minimum(
                    weights[idx] * ratio, weights[idx] * ratio.clamp(0.8, 1.2)
                ).mean()
                vf = 0.5 * (value - ret[idx]).square().mean()
                ent = -(log.exp() * log).sum(1).mean()
                loss = p + 0.5 * vf - (0.008 - 0.006 * it / updates) * ent
                if variant != "nobc":
                    sel = torch.randint(len(x_demo), (192,), device="cuda", generator=token)
                    loss += 0.025 * F.cross_entropy(
                        net.actor(masked(x_demo[sel], extra)), y_demo[sel]
                    )
                opt.zero_grad(set_to_none=True)
                loss.backward()
                norm = torch.nn.utils.clip_grad_norm_(net.parameters(), 0.5)
                opt.step()
                stats.append(torch.stack([loss.detach(), ent.detach(), norm.detach()]))
        torch.cuda.synchronize()
        dt = time.perf_counter() - start
        wall += dt
        physics += int(tally[5])
        r = dict(
            update=it,
            seconds=dt,
            rate=size / dt,
            reward=rew.mean().item(),
            **dict(
                zip(
                    "episodes kills clean harm miss physics dash_requests dash_starts".split(),
                    tally.tolist(),
                    strict=True,
                )
            ),
            **dict(
                zip(["loss", "entropy", "grad"], torch.stack(stats).mean(0).tolist(), strict=True)
            ),
        )
        if it == 1 or it % every == 0 or it == updates:
            score = validate(valid, net, extra)
            r["validation"] = score
            package = dict(
                net=net.state_dict(),
                update=it,
                extra=extra,
                variant=variant,
                seed=seed,
                validation=score,
            )
            torch.save(
                package
                | dict(
                    optimizer=opt.state_dict(),
                    state=env.save(),
                    rng=torch.cuda.get_rng_state(),
                    token=token.get_state(),
                    track=[objective.seen, objective.returned, objective.last],
                ),
                ck / f"update-{it:04d}.pt",
            )
            if best is None or rank(score) > rank(best["validation"]):
                best = dict(update=it, validation=score)
                torch.save(package, folder / "agent.pt")
                export(net, folder / "actor.npz")
            print(
                variant,
                seed,
                it,
                [score[k] for k in ("n", "clean", "miss", "dash_requests", "ready_pass", "cost")],
                flush=True,
            )
        with (folder / "train.jsonl").open("a") as f:
            f.write(json.dumps(r, allow_nan=False) + "\n")
    summary = best | dict(
        variant=variant,
        seed=seed,
        seconds=wall,
        decisions=size * updates,
        rate=size * updates / wall,
        physics=physics,
        peak_mib=torch.cuda.max_memory_allocated() / 2**20,
    )
    write(folder / "summary.json", summary)
    return summary


def run(args):
    cases = read(CFG / "train.json")
    val = read(CFG / "validation.json")
    with np.load(OUT / "teacher/demos.npz") as data:
        demo = (
            torch.tensor(data["obs"], device="cuda").reshape(-1, 80),
            torch.tensor(data["label"], device="cuda").reshape(-1),
        )
    valid = Runner(paired(prepare(val * 3, seed=4764)))
    print("validation start", validate(valid, Agent().cuda()), flush=True)
    for seed in args.seeds:
        bank = paired(prepare(cases, seed=seed))
        bank = subset(bank, legal(bank).nonzero().flatten())
        for variant in args.variants:
            folder = args.out / f"{variant}-{seed}"
            train_one(folder, variant, seed, bank, valid, demo, args.updates, args.every)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=OUT / "train")
    p.add_argument("--updates", type=int, default=48)
    p.add_argument("--every", type=int, default=8)
    p.add_argument("--seeds", nargs="+", type=int, default=list(SEEDS))
    p.add_argument("--variants", nargs="+", choices=VARIANTS, default=list(VARIANTS))
    with torch.cuda.stream(torch.cuda.Stream()):
        run(p.parse_args())
