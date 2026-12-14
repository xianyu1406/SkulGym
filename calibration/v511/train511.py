"""Bounded, mutually exclusive high-only and movement-only corrections."""

from pathlib import Path
import time, json, random
import numpy as np
import torch
from torch import nn
import torch.nn.functional as F
from common511 import OUT, V51, ROOT, CFG, read, write, sha, now, csvout
from batch51 import (
    high_actor,
    low_actor,
    greedy,
    alternatives,
    pair_features,
    rank,
    Priority,
    Batch,
    statistics,
)
from batch5 import prepare, legal, gather, join
from teach511 import SEEDS, exposed, opening_bank, action
from branch511 import init

SEED = 511131
VAL = (288041, 414091, 615190, 301051, 241781, 537039, 885032, 356179)


def start():
    folder = OUT / "training"
    if folder.exists():
        raise FileExistsError(folder)
    stats = read(OUT / "teacher/stats.json")
    if not (stats["stable_high"] and stats["stable_low"] and stats["earlier"]):
        raise RuntimeError("missing cross-draw evidence")
    folder.mkdir()
    write(
        OUT / "decision.json",
        dict(
            time=now(),
            seed=SEED,
            rounds=1,
            limits={"target_ft": 96, "defence": 320},
            evaluate_every={"target_ft": 24, "defence": 80},
            anchors="Frozen V5.1 active for both. target_ft: only shared scoring parameters. defence: only a 4-way movement head with active unchanged.",
            high_labels="Only cross-draw priority rescues. No control or moved samples used for selecting priorities.",
            goal="Max dual, clean; minimize loss, worst, P95 and cost. Best among four bounded checkpoints for diagnostic evaluation, never replace the original weights.",
            evidence=stats,
            validation_streams=VAL,
        ),
    )
    return folder


def movement():
    return nn.Sequential(
        nn.Linear(80, 48), nn.Tanh(), nn.Linear(48, 32), nn.Tanh(), nn.Linear(32, 4)
    )


def export(net, path):
    np.savez(
        path,
        **{
            f"{k}{i}": getattr(net[j], param).detach().cpu().numpy()
            for i, j in enumerate((0, 2, 4))
            for k, param in (("w", "weight"), ("b", "bias"))
        },
    )


@torch.no_grad()
def high_examples():
    tasks = read(CFG / "train.json")
    good = [
        t
        for t in read(OUT / "teacher/edits.json")
        if t["kind"] == "priority" and t["robust"] and not t["unchanged_safe"]
    ]
    assert len(good) == read(OUT / "teacher/stats.json")["stable_high"]
    ids = torch.tensor([t["index"] for t in good], device="cuda")
    bank = join([gather(prepare(tasks, seed=seed), ids) for seed in SEEDS])
    n = len(bank[0])
    env = Priority([], n, bank=bank, auto=False)
    env.reset(torch.arange(n, device="cuda"))
    lo, hi = init("cuda")
    target = torch.tensor([t["candidate"] for t in good], device="cuda").repeat(len(SEEDS), 1)
    hero = []
    zs = []
    clean = torch.zeros(n, dtype=torch.bool, device="cuda")
    for j in range(180):
        if j < 4:
            x = pair_features(env.obs, env.time == 0, env.age)
            take = target[:, j].bool()
            valid = env.available()
            hero.append(x[valid])
            zs.append(take.long()[valid])
        else:
            take = greedy(hi, env.obs, env.age, env.time == 0)
        env.choose(take)
        _, _, _, _, m = env.step(lo(env.obs).argmax(1))
        clean |= m["clean"]
        if env.done.all():
            break
    assert clean.all()
    return torch.cat(hero), torch.cat(zs)


def val_bank(device):
    q = read(CFG / "validation.json")
    b = join([prepare(q, device, seed=seed) for seed in VAL])
    return gather(b, legal(b).nonzero().flatten())


@torch.no_grad()
def validate(agent, mode, runner, lo, hi):
    e = runner.env
    e.reset(runner.ix)
    device = e.device
    totals = torch.zeros(e.n, 14, dtype=torch.long, device=device)
    n_override = 0
    for j in range(180):
        opening = e.time == 0
        switch, key, before, other = action(
            e,
            lo,
            agent if mode == "target_ft" else hi,
            mode if mode in ("near", "nearest_live", "hold_active", "key_gate") else "active",
        )
        manual = e.choose(switch)
        if mode == "defence":
            value = agent(e.obs).argmax(1)
            update = (value > 0) & exposed(e.obs) & ~e.done
            n_override = n_override + ((key != value - 1) & update).sum()
            key = torch.where(update, value - 1, key)
        _, _, _, _, m = runner.step(key)
        log = m["log"]
        valid = m["elapsed"] > 0
        totals += torch.stack(
            [
                m["killed"],
                m["clean"],
                m["loss"],
                m["elapsed"],
                m["miss"],
                (log[:, :, 7] > 0).sum(1),
                (key >= 6) & valid,
                (log[:, :, 6] == 7).sum(1),
                manual,
                manual & (other == before),
                m["switched"],
                (log[:, :, 15].gt(0) & log[:, :, 26].gt(0)).sum(1),
                opening & switch,
                ((key >= 3) & (key < 6)) & valid,
            ],
            1,
        )
        if j % 20 == 19 and e.done.all():
            break
    return statistics(totals) | dict(overrides=int(n_override))


def run():
    folder = start()
    torch.manual_seed(SEED)
    torch.cuda.manual_seed_all(SEED)
    lo, hi = init("cuda")
    for net in (lo, hi):
        net.requires_grad_(False)
    validation = Batch(val_bank("cuda"))
    refs = {
        k: validate(None, k, validation, lo, hi)
        for k in ("active", "key_gate", "near", "nearest_live", "hold_active")
    }
    print("frozen", refs["active"], flush=True)
    write(folder / "reference.json", refs)
    xh, yh = high_examples()
    np.savez_compressed(folder / "priority.npz", x=xh.cpu().numpy(), label=yh.cpu().numpy())
    with np.load(OUT / "teacher/demonstrations.npz") as d:
        x = torch.tensor(d["x"], device="cuda")
        y = torch.tensor(d["y"], device="cuda")
    with np.load(V51 / "teacher/examples.npz") as d:
        # Original training observations as KL anchors only, not as targets.
        xa = torch.tensor(d["x"].reshape(-1, 2, 52), device="cuda")
    model_dir = OUT / "model"
    model_dir.mkdir()
    summary = []
    checks = []
    for mode, steps, lr in (("target_ft", 96, 0.00035), ("defence", 320, 0.0018)):
        stage = folder / mode
        stage.mkdir()
        if mode == "target_ft":
            net = high_actor(V51 / "model/active.pt", "cuda")
            module = net.scorer
        else:
            net = module = movement().cuda()
        module.train()
        opt = torch.optim.Adam(module.parameters(), lr=lr, eps=1e-5, fused=True)
        best = None
        log = []
        torch.cuda.synchronize()
        start_time = time.perf_counter()
        for it in range(1, steps + 1):
            if mode == "target_ft":
                ix = torch.randint(len(xh), (128,), device="cuda")
                anchors = xa[torch.randint(len(xa), (384,), device="cuda")]
                target = hi.scorer(anchors).squeeze(-1).softmax(1)
                raw = module(xh[ix]).squeeze(-1)
                loss = F.cross_entropy(raw, yh[ix]) + 0.85 * F.kl_div(
                    module(anchors).squeeze(-1).log_softmax(1), target, reduction="batchmean"
                )
            else:
                ix = torch.randint(len(x), (384,), device="cuda")
                weight = torch.tensor([1.0, 2.0, 2.0, 2.0], device="cuda")
                raw = module(x[ix])
                loss = F.cross_entropy(raw, y[ix], weight=weight)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(module.parameters(), 0.6)
            opt.step()
            entry = dict(update=it, loss=float(loss.detach()))
            if it % (steps // 4) == 0:
                scores = validate(net, mode, validation, lo, hi)
                entry.update(scores)
                record = dict(
                    net=net.state_dict(),
                    optimizer=opt.state_dict(),
                    update=it,
                    metrics=scores,
                    seed=SEED,
                    mode=mode,
                    rng=torch.cuda.get_rng_state(),
                )
                p = stage / f"update-{it:03d}.pt"
                torch.save(record, p)
                checks.append(
                    dict(
                        mode=mode,
                        step=it,
                        file=p.relative_to(OUT).as_posix(),
                        sha256=sha(p),
                        **scores,
                    )
                )
                if not best or rank(scores) > rank(best["validation"]):
                    best = dict(mode=mode, update=it, validation=scores)
                    torch.save(
                        {k: v for k, v in record.items() if k not in ("optimizer", "rng")},
                        model_dir / (mode + ".pt"),
                    )
                    export(module, model_dir / (mode + ".npz"))
                print(
                    mode,
                    it,
                    [scores[k] for k in ("clean", "loss", "worst", "p95", "active", "overrides")],
                    flush=True,
                )
            log.append(entry)
            with (stage / "training.jsonl").open("a") as fp:
                fp.write(json.dumps(entry) + "\n")
        torch.cuda.synchronize()
        summary.append(
            best
            | dict(
                seconds=time.perf_counter() - start_time,
                steps=steps,
                lr=lr,
                examples=len(xh) if mode == "target_ft" else len(x),
            )
        )
    csvout(folder / "checkpoints.csv", checks)
    write(model_dir / "selection.json", dict(baseline=refs, trained=summary))
    print("complete", summary)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        run()
