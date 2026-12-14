"""Small policy update after the frozen transfer, using development data only."""

import argparse, time, torch, json
from pathlib import Path
import numpy as np
from torch.nn import functional as F
from shared5 import ROOT, OUT, CFG, V41, read, sha, write, csvout
from batch5 import Engine, L, prepare, pair, gather, join, legal
from search5 import load_actor, Batch, masked, utility
from calibration.v4.train import advantages, serialize

SEEDS = (57121, 80317)


def validation_bank(device="cuda"):
    q = read(CFG / "val.json")
    bank = join([pair(prepare(q, device, seed=s)) for s in (24013, 74097, 46039, 25113)])
    return gather(bank, legal(bank).nonzero().flatten())


def evaluate(model, runner, extra):
    r = runner.play(model, extra)
    t = r["t"]
    post = r["post"]
    phases = runner.bank[0][:, L.DCD] > 0
    return dict(
        n=len(t),
        kills=int(t[:, 1].sum()),
        clean=int(t[:, 0].sum()),
        loss=int(t[:, 2].sum()),
        post=int(post.sum()),
        switches=int(t[:, 9].sum()),
        miss=int(t[:, 3].sum()),
        casts=int(t[:, 8].sum()),
        median=float(torch.quantile(t[:, 4].float(), 0.5)),
        p95=float(torch.quantile(t[:, 4].float(), 0.95)),
        dash_requests=int(t[:, 5].sum()),
        dash_starts=int(t[:, 6].sum()),
        attack_requests=int(t[:, 7].sum()),
        cold_n=int(phases.sum()),
        cold_clean=int(t[phases, 0].sum()),
        cost=int(utility(t).sum()),
    )


def rank(a):
    return (a["kills"], a["clean"], -a["loss"], -a["post"], a["cold_clean"], -a["cost"])


def training_bank(seed):
    cases = read(CFG / "train.json")
    all_rows = pair(prepare(cases, seed=seed))
    src = gather(all_rows, legal(all_rows).nonzero().flatten())
    # Oversample real failure prefixes from the simulation and their 16-tick earlier handovers.
    with np.load(OUT / "teacher/examples.npz") as z:
        teacher = tuple(torch.as_tensor(z[k], device="cuda") for k in ("s", "w", "priority"))
        observation = torch.as_tensor(z["obs"], device="cuda").reshape(-1, 80)
        labels = torch.as_tensor(z["labels"], device="cuda").reshape(-1)
    return join([src, teacher, teacher]), observation, labels


def train(folder, seed, extra, bank, dx, dy, val, updates):
    folder.mkdir(parents=True, exist_ok=False)
    ck = folder / "checkpoints"
    ck.mkdir()
    torch.manual_seed(seed)
    torch.cuda.manual_seed_all(seed)
    net = load_actor().train()
    reference = load_actor().requires_grad_(False)
    token = torch.Generator(device="cuda").manual_seed(seed)
    bc = torch.optim.Adam(net.actor.parameters(), lr=0.00035, eps=1e-5, fused=True)
    n, h = 1024, 48
    cfg = dict(
        seed=seed,
        extra=extra,
        updates=updates,
        bc=56,
        n=n,
        h=h,
        repeat=4,
        epochs=3,
        minibatch=4096,
        gamma=0.991,
        gae=0.955,
        lr=0.00042,
        device=torch.cuda.get_device_name(),
        torch=str(torch.__version__),
        initial=sha(V41 / "model/agent.pt"),
        examples=sha(OUT / "teacher/examples.npz"),
        train=sha(CFG / "train.json"),
        validation=sha(CFG / "val.json"),
        horizon=720,
    )
    write(folder / "settings.json", cfg)
    with (folder / "imitation.jsonl").open("w") as out:
        for j in range(56):
            ids = torch.randint(len(dx), (512,), device="cuda", generator=token)
            y = net.actor(masked(dx[ids], extra))
            loss = F.cross_entropy(y, dy[ids])
            bc.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(net.actor.parameters(), 0.6)
            bc.step()
            out.write(
                json.dumps(
                    dict(
                        step=j + 1,
                        loss=loss.item(),
                        agreement=float((y.argmax(1) == dy[ids]).float().mean()),
                    )
                )
                + "\n"
            )
    write(folder / "bc-validation.json", evaluate(net, val, extra))
    opt = torch.optim.Adam(net.parameters(), lr=0.00042, eps=1e-5, fused=True)
    trainer = Batch(bank, n=n, auto=True, seed=seed)
    env = trainer.env
    env.g.manual_seed(seed)
    env.reset()
    x = torch.empty(h, n, 80, device="cuda")
    end = torch.empty_like(x)
    value, returns, logp, term, trunc = [torch.empty(h, n, device="cuda") for _ in range(5)]
    chosen = torch.empty(h, n, device="cuda", dtype=torch.long)
    best = None
    wall = 0
    total = 0
    torch.cuda.reset_peak_memory_stats()
    for it in range(1, updates + 1):
        opt.param_groups[0]["lr"] = 0.00042 * (1 - 0.8 * (it - 1) / updates)
        torch.cuda.synchronize()
        tic = time.perf_counter()
        counts = torch.zeros(10, device="cuda")
        with torch.no_grad():
            for j in range(h):
                x[j].copy_(masked(env.obs, extra))
                logits, v = net(x[j])
                a = (logits - torch.empty_like(logits).exponential_().log()).argmax(1)
                value[j].copy_(v)
                chosen[j].copy_(a)
                logp[j].copy_(logits.log_softmax(-1).gather(1, a[:, None]).flatten())
                _, reward, t, u, m = trainer.step(a)
                returns[j].copy_(reward)
                term[j].copy_(t)
                trunc[j].copy_(u)
                end[j].copy_(masked(m["terminal"], extra))
                counts += torch.stack(
                    [
                        (t | u).sum(),
                        m["killed"].sum(),
                        m["clean"].sum(),
                        m["loss"].sum(),
                        m["miss"].sum(),
                        m["elapsed"].sum(),
                        m["switched"].sum(),
                        (m["post"] * (t | u)).sum(),
                        (a >= 6).sum(),
                        (m["log"][:, :, 6] == 7).sum(),
                    ]
                )
            boot = net.critic(end.flatten(0, 1)).view(h, n)
            adv = advantages(returns, value, boot, term, trunc, 0.991, 0.955)
            ref = reference.actor(masked(x.flatten(0, 1), False)).softmax(-1)
            ret = (adv + value).flatten()
            w = ((adv - adv.mean()) / (adv.std() + 1e-7)).flatten()
        stats = []
        for _ in range(3):
            for ix in torch.randperm(n * h, device="cuda").split(4096):
                logits, v = net(x.flatten(0, 1)[ix])
                log = logits.log_softmax(-1)
                ratio = (
                    log.gather(1, chosen.flatten()[ix, None]).flatten() - logp.flatten()[ix]
                ).exp()
                pol = -torch.minimum(ratio * w[ix], ratio.clamp(0.8, 1.2) * w[ix]).mean()
                vf = 0.5 * (v - ret[ix]).square().mean()
                ent = -(log * log.exp()).sum(-1).mean()
                trust = F.kl_div(log, ref[ix], reduction="batchmean")
                ids = torch.randint(len(dx), (192,), device="cuda", generator=token)
                guide = F.cross_entropy(net.actor(masked(dx[ids], extra)), dy[ids])
                loss = pol + 0.5 * vf - 0.004 * ent + 0.025 * trust + 0.02 * guide
                opt.zero_grad(set_to_none=True)
                loss.backward()
                norm = torch.nn.utils.clip_grad_norm_(net.parameters(), 0.5)
                opt.step()
                stats.append(
                    torch.stack(
                        (
                            loss.detach(),
                            pol.detach(),
                            vf.detach(),
                            ent.detach(),
                            guide.detach(),
                            norm.detach(),
                        )
                    )
                )
        torch.cuda.synchronize()
        dt = time.perf_counter() - tic
        wall += dt
        total += int(counts[5])
        row = dict(
            update=it,
            seconds=dt,
            dps=n * h / dt,
            reward=float(returns.mean()),
            **dict(
                zip(
                    "episodes kills clean harm miss physics switches post requests dashes".split(),
                    counts.tolist(),
                    strict=True,
                )
            ),
            **dict(
                zip(
                    "loss policy value entropy imitation norm".split(),
                    torch.stack(stats).mean(0).tolist(),
                    strict=True,
                )
            ),
        )
        if it % 6 == 0 or it in (1, updates):
            metrics = evaluate(net, val, extra)
            row["validation"] = metrics
            package = dict(
                net=net.state_dict(),
                seed=seed,
                update=it,
                validation=metrics,
                extra=extra,
                repeat=4,
            )
            torch.save(
                package
                | dict(
                    optimizer=opt.state_dict(),
                    snapshot=env.save(),
                    rng=torch.cuda.get_rng_state(),
                    token=token.get_state(),
                ),
                ck / f"update-{it:04d}.pt",
            )
            if not best or rank(metrics) > rank(best["validation"]):
                best = dict(update=it, validation=metrics)
                torch.save(package, folder / "agent.pt")
                serialize(net, folder / "actor.npz")
            print(
                folder.name,
                it,
                metrics["clean"],
                metrics["loss"],
                metrics["post"],
                metrics["miss"],
                metrics["median"],
                flush=True,
            )
        with (folder / "train.jsonl").open("a") as fp:
            fp.write(json.dumps(row, allow_nan=False) + "\n")
    write(
        folder / "summary.json",
        best
        | dict(
            seed=seed,
            extra=extra,
            physics=total,
            decisions=n * h * updates,
            seconds=wall,
            rate=n * h * updates / wall,
            peak_mib=torch.cuda.max_memory_allocated() / 2**20,
        ),
    )


def run(args):
    first = read(OUT / "first/session.json")
    assert (
        first["matched"]
        and first["removed"]
        and first["game_exited"]
        and len(first["trials"]) == len(read(OUT / "first-order.json"))
    )
    assert read(OUT / "teacher/stats.json")["corrected"] > 0
    val = Batch(validation_bank())
    baseline = evaluate(load_actor(), val, False)
    print("validation baseline", baseline, flush=True)
    args.out.mkdir(exist_ok=False, parents=True)
    write(args.out / "baseline.json", baseline)
    for seed in args.seeds:
        bank, dx, dy = training_bank(seed)
        for extra in (False, True):
            train(
                args.out / f"{'public80' if extra else 'base72'}-{seed}",
                seed,
                extra,
                bank,
                dx,
                dy,
                val,
                args.updates,
            )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=OUT / "train")
    p.add_argument("--updates", type=int, default=36)
    p.add_argument("--seeds", type=int, nargs="+", default=list(SEEDS))
    with torch.cuda.stream(torch.cuda.Stream()):
        run(p.parse_args())
