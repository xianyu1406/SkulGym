"""Only high-level shared parameters are optimized. V5 actor is read-only."""

import argparse, time, json
from pathlib import Path
import torch
import torch.nn.functional as F
import numpy as np
from common51 import CFG, OUT, DIGEST, read, write, sha, csvout, verify_low
from batch51 import (
    Batch,
    Selector,
    pair_features,
    margin_for,
    prepare,
    legal,
    gather,
    validation_bank,
    statistics,
    rank,
)
from policy51 import HYSTERESIS
from calibration.v4.train import advantages

SEEDS = (11371, 57137, 87175)


def load_data():
    with np.load(OUT / "teacher/examples.npz") as z:
        x = torch.tensor(z["x"], device="cuda").reshape(-1, 2, 52)
        y = torch.tensor(z["label"], device="cuda").repeat_interleave(z["x"].shape[1])
        w = torch.tensor(z["weight"], device="cuda").repeat_interleave(z["x"].shape[1])
    return x, y, w


def samples(data, first=False):
    x, y, w = data
    ok = w > 0
    if first:
        ok &= x[:, :, 50].sum(1) == 0
    return x[ok], y[ok], w[ok]


def imitation(net, data, steps, lr, generator):
    x, y, w = data
    opt = torch.optim.Adam(net.scorer.parameters(), lr=lr, fused=True)
    history = []
    for k in range(steps):
        batch = torch.randint(len(x), (512,), device="cuda", generator=generator)
        scores = net.scorer(x[batch]).squeeze(-1)
        loss = (F.cross_entropy(scores, y[batch], reduction="none") * w[batch]).mean()
        opt.zero_grad(set_to_none=True)
        loss.backward()
        torch.nn.utils.clip_grad_norm_(net.scorer.parameters(), 0.8)
        opt.step()
        history.append(torch.stack((loss.detach(), (scores.argmax(1) == y[batch]).float().mean())))
    return torch.stack(history).cpu().tolist()


def save_checkpoint(folder, net, k, stats, kind, **additional):
    pack = dict(net=net.state_dict(), step=k, validation=stats, kind=kind)
    torch.save(pack | additional, folder / f"step-{k:03d}.pt")


def retain(folder, best):
    pkg = torch.load(folder / f"step-{best:03d}.pt", weights_only=True, map_location="cpu")
    net = Selector()
    net.load_state_dict(pkg["net"])
    net.export(folder / "actor.npz")
    torch.save({k: pkg[k] for k in ("net", "step", "validation", "kind")}, folder / "agent.pt")


def trial(folder, seed, mode, initial, bank, demo, val, updates):
    folder.mkdir(parents=True, exist_ok=False)
    margin = 0.0 if mode == "free" else HYSTERESIS
    n = 768
    h = 32
    bs = 3072
    epochs = 3
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    token = torch.Generator(device="cuda").manual_seed(seed + 19)
    net = Selector().cuda()
    net.load_state_dict(initial)
    opt = torch.optim.Adam(net.parameters(), lr=0.001, eps=1e-5, fused=True)
    runner = Batch(bank, n=n, auto=True, seed=seed)
    e = runner.env
    e.g.manual_seed(seed)
    e.reset()
    start = statistics(val.play(net, margin))
    save_checkpoint(folder, net, 0, start, mode)
    best = 0
    winner = start
    write(
        folder / "settings.json",
        dict(
            mode=mode,
            seed=seed,
            h=h,
            n=n,
            steps=updates,
            batch=bs,
            epochs=epochs,
            margin=margin,
            low=DIGEST,
            train_sha=sha(CFG / "train.json"),
            validation_sha=sha(CFG / "val.json"),
            gamma=0.991,
            lam=0.955,
            gpu=torch.cuda.get_device_name(),
            torch=str(torch.__version__),
            initial_validation=start,
        ),
    )

    def f(*shape, dtype=torch.float32):
        return torch.empty(h, n, *shape, device="cuda", dtype=dtype)

    x = f(2, 52)
    next_x = f(2, 52)
    labels = f(dtype=torch.long)
    oldp, values, rew, term, trunc, mask, threshold = [f() for _ in range(7)]
    x_demo, y_demo, w_demo = demo
    wall = 0.0
    physics = 0
    torch.cuda.reset_peak_memory_stats()
    for it in range(1, updates + 1):
        opt.param_groups[0]["lr"] = 0.0011 * (1 - 0.75 * (it - 1) / updates)
        torch.cuda.synchronize()
        tic = time.perf_counter()
        counts = torch.zeros(10, device="cuda")
        with torch.no_grad():
            for j in range(h):
                obs = e.obs
                opening = e.time == 0
                avail = e.available()
                feats = pair_features(obs, opening, e.age)
                logits, v = net(feats)
                cost = margin_for(obs, opening, e.age, margin)
                logits[:, 1] -= cost
                choice = (logits - torch.empty_like(logits).exponential_().log()).argmax(1)
                x[j].copy_(feats)
                labels[j].copy_(choice)
                threshold[j].copy_(cost)
                values[j].copy_(v)
                mask[j].copy_(avail)
                oldp[j].copy_(logits.log_softmax(1).gather(1, choice[:, None]).flatten())
                previous = runner.low(obs).argmax(1)
                switched = e.choose(choice)
                act = runner.low(e.obs).argmax(1)
                noop = switched & (act == previous)
                _, reward, t, u, m = runner.step(act)
                if margin:
                    reward = reward - 0.047 * switched - 0.065 * noop
                rew[j].copy_(reward)
                term[j].copy_(t)
                trunc[j].copy_(u)
                next_x[j].copy_(pair_features(m["terminal"], torch.zeros_like(opening), e.age))
                counts += torch.stack(
                    [
                        (t | u).sum(),
                        m["killed"].sum(),
                        m["clean"].sum(),
                        m["loss"].sum(),
                        m["elapsed"].sum(),
                        m["miss"].sum(),
                        switched.sum(),
                        noop.sum(),
                        avail.sum(),
                        m["switched"].sum(),
                    ]
                )
            boot = net.critic(next_x.mean(2)).reshape(h, n)
            adv = advantages(rew, values, boot, term, trunc, 0.991, 0.955)
            returns = (values + adv).flatten()
            w = mask.flatten()
            mu = (adv.flatten() * w).sum() / w.sum().clamp_min(1)
            scale = (((adv.flatten() - mu).square() * w).sum() / w.sum().clamp_min(1)).sqrt()
            norm = (adv.flatten() - mu) / (scale + 1e-7)
        losses = []
        for _ in range(epochs):
            for ix in torch.randperm(n * h, device="cuda").split(bs):
                log, v = net(x.flatten(0, 1)[ix])
                log[:, 1] -= threshold.flatten()[ix]
                prob = log.log_softmax(1)
                sample = w[ix]
                den = sample.sum().clamp_min(1.0)
                ratio = (
                    prob.gather(1, labels.flatten()[ix, None]).flatten() - oldp.flatten()[ix]
                ).exp()
                policy = (
                    -(
                        torch.minimum(ratio * norm[ix], ratio.clamp(0.8, 1.2) * norm[ix]) * sample
                    ).sum()
                    / den
                )
                entropy = (-(prob.exp() * prob).sum(1) * sample).sum() / den
                value = 0.5 * (v - returns[ix]).square().mean()
                ids = torch.randint(len(x_demo), (256,), device="cuda", generator=token)
                guide = (
                    F.cross_entropy(
                        net.scorer(x_demo[ids]).squeeze(-1), y_demo[ids], reduction="none"
                    )
                    * w_demo[ids]
                ).mean()
                loss = policy + 0.4 * value - 0.006 * entropy + 0.045 * guide
                opt.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(net.parameters(), 0.7)
                opt.step()
                losses.append(
                    torch.stack(
                        (
                            loss.detach(),
                            policy.detach(),
                            entropy.detach(),
                            value.detach(),
                            guide.detach(),
                        )
                    )
                )
        torch.cuda.synchronize()
        dt = time.perf_counter() - tic
        wall += dt
        physics += int(counts[4])
        r = dict(
            step=it,
            seconds=dt,
            dps=n * h / dt,
            **dict(
                zip(
                    "episodes kills clean harm physics miss switches noop choices forced".split(),
                    counts.tolist(),
                    strict=True,
                )
            ),
            **dict(
                zip(
                    "loss policy entropy value guide".split(),
                    torch.stack(losses).mean(0).tolist(),
                    strict=True,
                )
            ),
        )
        if it % 6 == 0 or it == updates:
            metrics = statistics(val.play(net, margin))
            r["validation"] = metrics
            save_checkpoint(
                folder,
                net,
                it,
                metrics,
                mode,
                optimizer=opt.state_dict(),
                snapshot=e.save(),
                rng=torch.cuda.get_rng_state(),
                token=token.get_state(),
            )
            if rank(metrics) > rank(winner):
                best = it
                winner = metrics
            print(
                seed,
                mode,
                it,
                [
                    metrics[k]
                    for k in ("n", "clean", "loss", "median", "p95", "active", "unchanged", "miss")
                ],
                flush=True,
            )
        with (folder / "ppo.jsonl").open("a") as fp:
            fp.write(json.dumps(r, allow_nan=False) + "\n")
    retain(folder, best)
    write(
        folder / "summary.json",
        dict(
            seed=seed,
            mode=mode,
            best=best,
            validation=winner,
            seconds=wall,
            rate=updates * h * n / wall,
            decisions=updates * h * n,
            physics=physics,
            peak_mib=torch.cuda.max_memory_allocated() / 2**20,
        ),
    )


def run(folder, seeds, updates):
    folder.mkdir(exist_ok=False, parents=True)
    val = Batch(validation_bank("cuda"))
    baselines = {
        name: statistics(val.play(name))
        for name in ("near", "far", "nearest_live", "low_hp", "warning")
    }
    write(folder / "baselines.json", baselines)
    print(baselines, flush=True)
    data = load_data()
    opened = samples(data, True)
    all_cases = samples(data)
    cases = read(CFG / "train.json")
    for seed in seeds:
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
        token = torch.Generator(device="cuda").manual_seed(seed)
        net = Selector().cuda()
        dst = folder / f"opening-{seed}"
        dst.mkdir()
        torch.cuda.synchronize()
        tic = time.perf_counter()
        start = imitation(net, opened, 440, 0.002, token)
        opening_time = time.perf_counter() - tic
        a = statistics(val.play(net, 0, True))
        save_checkpoint(dst, net, 440, a, "opening")
        retain(dst, 440)
        write(
            dst / "summary.json",
            dict(seed=seed, best=440, mode="opening", validation=a, seconds=opening_time),
        )
        print("opening", seed, a, flush=True)
        tic = time.perf_counter()
        mid = imitation(net, all_cases, 620, 0.00125, token)
        write(
            dst / "imitation.json",
            dict(opening=start, full=mid, full_seconds=time.perf_counter() - tic),
        )
        bank = prepare(cases, seed=seed)
        bank = gather(bank, legal(bank).nonzero().flatten())
        for mode in ("free", "hysteresis"):
            trial(
                folder / f"{mode}-{seed}",
                seed,
                mode,
                net.state_dict(),
                bank,
                all_cases,
                val,
                updates,
            )
        verify_low()


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=OUT / "train")
    p.add_argument("--seeds", type=int, nargs="+", default=SEEDS)
    p.add_argument("--updates", type=int, default=36)
    args = p.parse_args()
    with torch.cuda.stream(torch.cuda.Stream()):
        run(args.out, args.seeds, args.updates)
