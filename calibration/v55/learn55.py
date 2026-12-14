"""GPU counterfactual target ranking. No game, wall-clock input or room identity required."""

import time
import torch
import psutil
from torch import nn
import common55
from heldout54 import forks, model
from training54 import samples
from common55 import *

SETS = {"train": (553391, 1152, 3), "validation": (553452, 128, 3), "test": (553545, 160, 3)}
SEEDS = [5522, 5548, 5564]


def generate():
    prior = {}
    data = {}
    for split, (seed, n, d) in SETS.items():
        data[split] = samples(seed, n, d)
        for t in data[split]:
            key = (
                t["face"],
                t["cd"],
                tuple(
                    (a["family"], a["x"] // 150, a["hp"] // 4, a["face"], a["phase"] // 4)
                    for a in t["actors"]
                ),
            )
            assert prior.setdefault(key, split) == split
    return data


def cpu_net(path):
    m = model()
    m.load_state_dict(torch.load(path, map_location="cpu", weights_only=True))
    return m.eval()


def export(net, p):
    np.savez(p, **{k: v.cpu().detach().numpy() for k, v in net.state_dict().items()})


def cost(r):
    # Death/timeout, total loss, first 64 ticks, and elapsed time are the only targets.
    return (
        (r[:, :, 3] == 0) * 28.0
        + r[:, :, 7].float() / 6.0
        + 0.10 * r[:, :, 1]
        + r[:, :, 3] / 1150.0
    )


def stat(x, r, idx, policy):
    i = torch.arange(len(r), device=x.device)
    state = r[i, idx]
    arg = cost(r)
    return dict(
        policy=policy,
        n=len(r),
        win=int((state[:, 3] > 0).sum()),
        clean=int(((state[:, 3] > 0) & (state[:, 7] == 0)).sum()),
        loss=int(state[:, 7].sum()),
        early=int(state[:, 1].sum()),
        ticks=int(state[:, 3].sum()),
        regret=round(float((arg[i, idx] - arg.amin(1)).mean()), 7),
    )


def rank(r):
    return (-r["win"], -r["clean"], r["loss"], r["early"], r["ticks"])


def sync(dev):
    if dev == "cuda":
        torch.cuda.synchronize()


def fit(x, r, y, ref, seed, folder, dev):
    torch.manual_seed(seed)
    net = model().to(dev)
    opt = torch.optim.AdamW(net.parameters(), lr=0.003)
    saved = folder / str(seed)
    saved.mkdir(exist_ok=True)
    q = cost(r)
    labels = q - q.mean(1, keepdim=True)
    stats = []
    for step in range(1, 401):
        path = saved / f"step-{step:04}.pt"
        if path.exists():
            d = torch.load(path, map_location="cpu", weights_only=True)
            net.load_state_dict(d["state"])
            opt.load_state_dict(d["opt"])
            torch.set_rng_state(d["rng"])
            if dev == "cuda":
                torch.cuda.set_rng_state(d["gpu"])
            stats = d["stats"]
            continue
        ix = torch.randint(0, len(x), (384,), device=dev)
        pred = net(x[ix]).squeeze(-1)
        a = pred - pred.mean(1, keepdim=True)
        lab = labels[ix]
        dist = nn.functional.smooth_l1_loss(a, lab)
        pref = nn.functional.cross_entropy(-pred * 1.8, torch.softmax(-lab * 1.8, 1))
        loss = dist + 0.35 * pref
        opt.zero_grad(set_to_none=True)
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.0)
        opt.step()
        if step % 40 == 0:
            with torch.no_grad():
                pick = net(y).squeeze(-1).argmin(1)
            record = stat(y, ref, pick, "student") | dict(
                seed=seed, step=step, objective=float(loss.detach())
            )
            stats.append(record)
            torch.save(
                dict(
                    state=net.state_dict(),
                    opt=opt.state_dict(),
                    stats=stats,
                    rng=torch.get_rng_state(),
                    gpu=torch.cuda.get_rng_state() if dev == "cuda" else None,
                ),
                path.with_suffix(".tmp"),
            )
            path.with_suffix(".tmp").replace(path)
            csvout(saved / "curve.csv", stats)
    return stats


def evaluate(folder, dev):
    registered = read(folder / "selection.json")
    with np.load(folder / "test.npz") as d:
        x, r = [torch.tensor(d[key], device=dev) for key in ["x", "r"]]
    stats = []
    for label, idx in [
        ("closest", x[:, :, 9].abs().argmin(1)),
        ("lowest_hp_cost", x[:, :, 6].argmin(1)),
        (
            "utility",
            (
                (
                    x[:, :, :9]
                    * torch.tensor([1.2, 2, 1.2, 0.8, 0.6, -1, -0.7, -1.5, -0.4], device=dev)
                ).sum(2)
            ).argmax(1),
        ),
        ("oracle", cost(r).argmin(1)),
    ]:
        stats.append(stat(x, r, idx, label))
    for key in ("critic", "student"):
        with np.load(CFG / (key + ".npz")) as pack:
            net = model().to(dev)
            net.load_state_dict({k: torch.from_numpy(pack[k]) for k in pack})
            with torch.no_grad():
                idx = net(x).squeeze(-1).argmin(1)
            stats.append(stat(x, r, idx, key))
    return stats


def train(dev="cuda"):
    folder = OUT / "learning"
    folder.mkdir(exist_ok=True)
    if (folder / "test.csv").exists():
        raise FileExistsError("frozen learning")
    plan = generate()
    if dev == "cuda":
        torch.cuda.reset_peak_memory_stats()
    proc = psutil.Process()
    data = {}
    bench = []
    for key, cases in plan.items():
        write(folder / (key + ".json"), cases)
        sync(dev)
        start = time.perf_counter()
        cpu = time.process_time()
        parts = [forks(cases[i : i + 256], dev) for i in range(0, len(cases), 256)]
        x, r = [torch.cat(z, 0) for z in zip(*parts)]
        sync(dev)
        dt = time.perf_counter() - start
        n = len(cases) * 3
        frames = r[:, :, 3].clone().masked_fill(r[:, :, 3] == 0, 720)
        bench.append(
            dict(
                part=key,
                seconds=dt,
                branches=n,
                branches_s=n / dt,
                success=int((r[:, :, 3] > 0).sum()),
                cpu_cores=(time.process_time() - cpu) / dt,
                peak_mib=torch.cuda.max_memory_allocated() / 2**20 if dev == "cuda" else 0,
                rss=proc.memory_info().rss / 2**20,
            )
        )
        print(bench[-1], flush=True)
        np.savez_compressed(folder / (key + ".npz"), x=x.cpu().numpy(), r=r.cpu().numpy())
        data[key] = (x, r)
    stats = []
    for seed in SEEDS:
        sync(dev)
        start = time.perf_counter()
        cpu = time.process_time()
        curve = fit(*data["train"], *data["validation"], seed, folder, dev)
        sync(dev)
        dt = time.perf_counter() - start
        bench.append(
            dict(
                part=str(seed),
                seconds=dt,
                updates_s=400 / dt,
                rows_s=400 * 384 / dt,
                cpu_cores=(time.process_time() - cpu) / dt,
                peak_mib=torch.cuda.max_memory_allocated() / 2**20 if dev == "cuda" else 0,
                rss=proc.memory_info().rss / 2**20,
            )
        )
        print(bench[-1], min(curve, key=rank), flush=True)
        stats.extend(curve)
    winner = min(stats, key=rank)
    csvout(folder / "curve.csv", stats)
    csvout(folder / "throughput.csv", bench)
    source = folder / str(winner["seed"]) / ("step-%04d.pt" % winner["step"])
    net = model()
    net.load_state_dict(torch.load(source, map_location="cpu", weights_only=True)["state"])
    export(net, CFG / "student.npz")
    export(cpu_net(V54 / "critic/critic.pt"), CFG / "critic.npz")
    write(
        folder / "selection.json",
        dict(
            chosen=winner,
            checkpoint=sha(source),
            student=sha(CFG / "student.npz"),
            device=dev,
            desc="Validation only. Three initial commitments per state. No online access to downstream outcomes.",
        ),
    )
    results = evaluate(folder, "cpu")
    csvout(folder / "test.csv", results)
    print(results)


if __name__ == "__main__":
    torch.set_num_threads(2)
    if torch.cuda.is_available():
        with torch.cuda.stream(torch.cuda.Stream()):
            train()
    else:
        train("cpu")
