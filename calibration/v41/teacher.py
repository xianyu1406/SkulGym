"""Batched offline edits. Every candidate gets the same full continuation by frozen V4."""

import time
import numpy as np
import torch
from batch41 import Agent, Runner, prepare, paired, subset, utility
from skulgym.duel41.core import CODES
from common41 import CFG, OUT, read, write, csvout
from skulgym.duel.core import prepare as old_prepare


def choices(dev):
    q = torch.arange(9**4, device=dev)
    return torch.stack([q // 9**j % 9 for j in range(4)])


@torch.no_grad()
def earlier(folder):
    prog = read(CFG / "stress.json")
    raw = old_prepare(prog, device="cuda", seed=240801, vary=True)
    ids = [i for i, q in enumerate(prog) if q["name"] in ("dash_36_26", "dash_39_26", "dash_42_26")]
    y = torch.tensor(ids, device="cuda")
    final = paired(subset(raw, y))[2]
    net = Agent().cuda()
    records = []
    a = choices("cuda").repeat(1, 6)
    for lead in (0, 16, 50):
        cases = [q | dict(keys=q["keys"][: len(q["keys"]) - lead]) for q in prog]
        ref = old_prepare(cases, device="cuda", seed=240801, vary=True)
        bank = (*paired(subset(ref, y))[:2], final)
        runner = Runner(bank, old=True, n=6 * 9**4)
        idx = torch.arange(6, device="cuda").repeat_interleave(9**4)
        total = runner.run(net, idx=idx, forced=a)["totals"].view(6, -1, 10)
        engine = runner.e.engine
        engine.load(bank, idx)
        codes = torch.tensor(CODES, device="cuda")
        for cmd in a:
            engine.tick(codes[cmd])
        from skulgym import layout as L

        ok = (engine.s[:, L.HP] == 100).view(6, -1).sum(1).tolist()
        for k in range(6):
            t = total[k]
            wins = t[:, 0].bool()
            best = int(utility(t).masked_fill(~wins, 10000000).argmin())
            records.append(
                dict(
                    name=prog[ids[k // 2]]["name"],
                    binding=("near", "far")[k % 2],
                    earlier=lead,
                    slot=int(final[k]),
                    survive16=ok[k],
                    wins=int(wins.sum()),
                    keys=[CODES[c] for c in a[:, best].tolist()] if wins.any() else [],
                    length=int(t[best, 4]) if wins.any() else None,
                )
            )
            if lead == 0:
                assert ok[k] == 0
    csvout(folder / "earlier.csv", records)
    print(
        "earlier",
        [(l, sum(r["wins"] > 0 for r in records if r["earlier"] == l)) for l in (0, 16, 50)],
        flush=True,
    )


def variations(cases, seed):
    n = len(cases)
    speed = torch.randint(
        47, 59, (n, 2), generator=torch.Generator().manual_seed(seed), dtype=torch.int32
    )
    sets = []
    for k in (0, 1, -1):
        drift = torch.tensor([k, -k])
        b = paired(
            prepare(cases, seed=seed + abs(k) * 90 + k, speeds=(speed + drift).clamp(47, 58))
        )
        sets.append((*b[:2], sets[0][2] if k else b[2]))
    return tuple(torch.stack(items, dim=1).flatten(0, 1) for items in zip(*sets, strict=True))


@torch.no_grad()
def teach(folder, cap=78, seed=5131):
    start = time.perf_counter()
    data = read(CFG / "train.json")
    bank = variations(data, seed)
    net = Agent().cuda()
    base = Runner(bank).run(net)
    t = base["totals"].view(-1, 3, 10)
    valid = base["valid"].view(-1, 3).all(1)
    inv = (t[:, 0, 0] == 0) & valid
    bad = torch.nonzero(inv).flatten()
    g = torch.Generator(device="cuda").manual_seed(814)
    bad = bad[torch.randperm(len(bad), generator=g, device="cuda")]
    high = torch.where(
        valid & (t[:, :, 0].sum(1) == 3), t[:, :, 3].sum(1) * 20 + t[:, :, 5].sum(1), -1
    )
    pick = torch.cat((bad[:cap], high.topk(24 if cap < 100 else 144).indices))
    records = []
    samples = []
    size = 3
    count = 9**4
    codes = choices("cuda")
    inputs = codes.repeat(1, size * 3)
    work = Runner(bank, n=size * 3 * count)
    slots = torch.arange(3, device="cuda")
    for off in range(0, len(pick), size):
        items = pick[off : off + size]
        if len(items) < size:
            items = torch.cat([items, items[:1].expand(size - len(items))])
        ids = (items[:, None] * 3 + slots).flatten()
        idx = ids.repeat_interleave(count)
        allout = work.run(net, idx=idx, forced=inputs)["totals"].reshape(size, 3, count, 10)
        feasible = (allout[:, :, :, 0] > 0).all(1)
        loss = utility(allout.view(-1, 10)).view(size, 3, count).sum(1)
        sel = loss.masked_fill(~feasible, 10**8).argmin(1)
        for k, n in enumerate(items.tolist()):
            if off + k >= len(pick):
                break
            win = int(feasible[k].sum())
            seq = codes[:, sel[k]].tolist()
            accept = win > 0 and (not t[n, 0, 0] or loss[k, sel[k]] + 9 < utility(t[n]).sum())
            records.append(
                dict(
                    index=n,
                    hash=data[n // 2]["hash"],
                    name=data[n // 2]["name"],
                    group=data[n // 2]["group"],
                    slot=int(bank[2][3 * n]),
                    original=t[n].tolist(),
                    original_keys=[CODES[x] for x in base["keys"][:, 3 * n].tolist()],
                    stable=win,
                    winner=[CODES[x] for x in seq] if win else None,
                    chosen=allout[k, :, sel[k]].tolist() if win else None,
                    accepted=bool(accept),
                )
            )
            if accept:
                samples.append((n, seq))
        if off % 15 == 0:
            print(off, len(samples), "stable edits", flush=True)
    assert samples
    ids = torch.tensor([n * 3 + j for n, seq in samples for j in range(3)], device="cuda")
    forced = torch.tensor([seq for n, seq in samples for _ in range(3)], device="cuda").T
    demo = Runner(bank, n=len(ids))
    verified = demo.run(net, idx=ids, forced=forced, raw=True)
    assert verified["totals"][:, 0].all()
    # Store exact initial states, public features and 4 labels for each verified continuation.
    np.savez_compressed(
        folder / "demos.npz",
        obs=verified["obs"][:, :4].cpu().numpy(),
        label=forced.T.cpu().numpy(),
        index=ids.cpu().numpy(),
        outcomes=verified["totals"].cpu().numpy(),
        **{
            key: v.cpu().numpy()
            for key, v in zip(("physical", "aux", "target"), subset(bank, ids), strict=True)
        },
    )
    write(folder / "search.json", records)
    meta = dict(
        seed=seed,
        universe=len(t),
        valid=int(valid.sum()),
        failures=len(bad),
        selected=len(records),
        sequences=len(records) * 3 * count,
        robust=len(samples),
        robust_corrected=sum(not r["original"][0][0] and r["accepted"] for r in records),
        n_labels=forced.numel(),
        seconds=time.perf_counter() - start,
        peak_mib=torch.cuda.max_memory_allocated() / 2**20,
    )
    write(folder / "search-stats.json", meta)
    print(meta, flush=True)


if __name__ == "__main__":
    import sys

    with torch.cuda.stream(torch.cuda.Stream()):
        if "earlier" in sys.argv:
            earlier(OUT / "results")
        else:
            (OUT / "teacher").mkdir(exist_ok=False)
            teach(OUT / "teacher", cap=99999)
