"""Offline-only intervention on development prefixes. No examination weights or inputs."""

import time
from pathlib import Path
import torch
import numpy as np
from shared5 import CFG, OUT, V41, C41, write, read, csvout, keyhash, CODES
from batch5 import prepare, pair, gather, join, legal, Engine, L
from skulgym.twin.graph import FastTwin as Twin
from batch41 import Agent, FastStep, masked
from teacher import choices


def load_actor(path=None, device="cuda"):
    net = Agent(None)
    d = torch.load(path or V41 / "model/agent.pt", map_location="cpu", weights_only=True)
    net.load_state_dict(d["net"])
    return net.to(device).eval()


class Batch:
    def __init__(self, bank, n=None, device="cuda", auto=False, seed=5001, horizon=720):
        self.bank = bank
        self.n = n or len(bank[0])
        self.env = Twin([], self.n, device=device, auto=auto, bank=bank, horizon=horizon, seed=seed)
        self.step = FastStep(self.env, device == "cuda")
        self.index = torch.arange(self.n, device=device)

    @torch.no_grad()
    def play(self, actor, extra=False, selected=None, edit=None, examples=False):
        e = self.env
        idx = self.index if selected is None else selected
        obs = e.reset(idx)
        totals = torch.zeros(self.n, 11, dtype=torch.long, device=e.device)
        first = []
        previous = []
        for t in range((e.horizon + 3) // 4):
            a = actor.actor(masked(obs, extra)).argmax(1)
            if t < 4:
                if edit is not None:
                    a = edit[t]
                first.append(a)
                if examples:
                    previous.append(obs.clone())
            obs, _, _, _, m = self.step(a)
            valid = m["elapsed"] > 0
            log = m["log"]
            totals += torch.stack(
                [
                    m["clean"],
                    m["killed"],
                    m["loss"],
                    m["miss"],
                    m["elapsed"],
                    valid & (a >= 6),
                    (log[:, :, 6] == 7).sum(1),
                    valid & (a >= 3) & (a < 6),
                    (log[:, :, 7] > 0).sum(1),
                    m["switched"],
                    (log[:, :, 35] > 0).sum(1),
                ],
                1,
            )
            if t % 16 == 15 and bool(e.done.all()):
                break
        return dict(
            t=totals,
            first=torch.stack(first),
            post=e.post.clone(),
            frames=e.time.clone(),
            x=torch.stack(previous, 1) if examples else None,
        )


def utility(t):
    return (
        t[..., 4]
        + 12 * t[..., 3]
        + 2 * t[..., 5]
        + t[..., 7]
        + 450 * (1 - t[..., 1])
        + 500 * (1 - t[..., 0])
        + 30 * t[..., 2]
    )


def bank3(data, seed):
    speed = torch.randint(47, 59, (len(data), 2), generator=torch.Generator().manual_seed(seed))
    bags = []
    for drift in (0, 1, -1):
        b = pair(
            prepare(
                data,
                seed=seed + drift,
                speeds=(speed + torch.tensor([drift, -drift])).clamp(47, 58),
            )
        )
        bags.append((b[0], b[1], bags[0][2] if drift else b[2]))
    return tuple(torch.stack(z, 1).flatten(0, 1) for z in zip(*bags, strict=True))


def enumerate16(bank, idx, group=8):
    n = 9**4
    e = Engine(n * group, "cuda", repeat=4)
    edits = choices("cuda")
    actions = torch.tensor(CODES, device="cuda")[edits].repeat(1, group)
    count = []
    for i in range(0, len(idx), group):
        ids = idx[i : i + group]
        batch = torch.cat([ids, ids[:1].expand(group - len(ids))])
        e.load(bank, batch.repeat_interleave(n))
        for a in actions:
            e.tick(a)
        count.append((e.s[:, L.HP] == 100).reshape(group, n).sum(1)[: len(ids)])
    return torch.cat(count).tolist() if count else []


def screened_early(tasks, unavoidable):
    from design5 import point, describe, prior

    old, stress = prior()
    locked = sum([read(CFG / (c + ".json")) for c in ("first", "val", "final")], [])
    busy = np.array([point(c["state"]) for c in locked])
    excluded = {
        q["hash"]
        for q in locked
        + read(CFG / "legacy.json")
        + sum((read(C41 / (s + ".json")) for s in ("train", "validation", "blind")), [])
        + read(V41 / "extra-lock.json")["initial"]
    }
    excluded.update(keyhash(q["keys"]) for q in old + stress)
    shortened = [c | dict(keys=c["keys"][:-16]) for c in tasks]
    candidates = [shortened[i // 2] for i in unavoidable]
    if not candidates:
        return [], shortened
    keep = []
    for i, q, z in zip(unavoidable, candidates, describe(candidates), strict=True):
        if keyhash(q["keys"]) in excluded or (abs(busy - point(z)) < 1).all(1).any():
            continue
        keep.append(i)
    return keep, shortened


@torch.no_grad()
def search(folder, limit=132, seed=610014):
    folder.mkdir(exist_ok=True, parents=True)
    if any(folder.iterdir()):
        raise FileExistsError(folder)
    start = time.perf_counter()
    data = read(CFG / "train.json")
    bank = bank3(data, seed)
    net = load_actor()
    r = Batch(bank).play(net)
    n = len(data) * 2
    good = legal(bank).view(n, 3).all(1)
    t = r["t"].view(n, 3, -1)
    bad = (good & (t[:, 0, 0] == 0)).nonzero().flatten()
    counts = enumerate16(bank, bad * 3)
    impossible = [j for j, k in zip(bad.tolist(), counts, strict=True) if not k]
    allowed, short = screened_early(data, impossible)
    base = (bad * 3).tolist()
    csvout(
        folder / "failures.csv",
        [
            dict(
                i=i // 3,
                kind=data[i // 6]["group"],
                prefix=data[i // 6]["name"],
                slot=int(bank[2][i]),
                survive16=c,
                loss=int(r["t"][i, 2]),
                post=int(r["post"][i]),
                eligible_early=i // 3 in allowed,
            )
            for i, c in zip(base, counts, strict=True)
        ],
    )
    early = bank3(short, seed)
    # Keep the originally assigned spawn ID in both worlds, irrespective of rank at the earlier time.
    early = (*early[:2], bank[2])
    early_ok = legal(early).view(n, 3).all(1).tolist()
    moved = [k for k in allowed if early_ok[k]]
    feasible = [i for i, k in zip(bad.tolist(), counts, strict=True) if k]
    print(
        "screen",
        n,
        "valid",
        int(good.sum()),
        "bad",
        len(bad),
        "post",
        int((r["post"][::3] > 0).sum()),
        "avoidable16",
        len(feasible),
        "impossible16",
        len(impossible),
        "eligible earlier",
        len(moved),
        flush=True,
    )
    import random

    g = random.Random(seed)
    g.shuffle(feasible)
    g.shuffle(moved)
    orig = feasible[:limit]
    chosen = orig + [i + n for i in moved[: limit // 2]]
    full = join([bank, early])
    nbase = len(bank[0])
    assert len(chosen) > 0
    orig_r = Batch(full, n=len(chosen) * 3, horizon=736)
    sample_index = torch.tensor(chosen, device="cuda")[:, None] * 3 + torch.arange(3, device="cuda")
    orig_r.env.limits.copy_(720 + 16 * (sample_index.flatten() >= nbase))
    before = orig_r.play(net, selected=sample_index.flatten())
    commands = choices("cuda")
    size = 3
    num = 9**4
    runner = Batch(full, n=size * 3 * num, horizon=736)
    records = []
    accepted = []
    for k in range(0, len(chosen), size):
        ix = sample_index[k : k + size]
        pick = torch.cat([ix, ix[:1].expand(size - len(ix), -1)]).reshape(-1).repeat_interleave(num)
        runner.env.limits.copy_(720 + 16 * (pick >= nbase))
        result = runner.play(net, selected=pick, edit=commands.repeat(1, size * 3))
        outcomes = result["t"].view(size, 3, num, -1)
        valid = (outcomes[:, :, :, 0] > 0).all(1)
        cost = utility(outcomes).sum(1)
        win = cost.masked_fill(~valid, 10000000).argmin(1)
        for i in range(len(ix)):
            b = chosen[i + k]
            index = b % n
            lead = 16 if b >= n else 0
            task = (short if lead else data)[index // 2]
            keys = commands[:, win[i]].tolist()
            success = int(valid[i].sum())
            # A moved start supplies a preventive example even if the unchanged agent also succeeds there.
            if success:
                accepted.append((b, keys))
            records.append(
                dict(
                    index=index,
                    lead=lead,
                    hash=keyhash(task["keys"]),
                    name=task["name"],
                    slot=int(full[2][b * 3]),
                    valid=success,
                    original=t[index, 0].tolist(),
                    unedited=before["t"][3 * (k + i) : 3 * (k + i + 1)].tolist(),
                    keys=[CODES[x] for x in keys] if success else [],
                    checked=outcomes[i, :, win[i]].tolist() if success else [],
                )
            )
        if k % 24 == 0:
            print(k, len(accepted), "stable", flush=True)
    write(folder / "choices.json", records)
    if accepted:
        sel = torch.tensor([b * 3 + j for b, _ in accepted for j in range(3)], device="cuda")
        labels = torch.tensor([a for _, a in accepted for j in range(3)], device="cuda").T
        check = Batch(full, n=len(sel), horizon=736)
        check.env.limits.copy_(720 + 16 * (sel >= nbase))
        verification = check.play(net, selected=sel, edit=labels, examples=True)
        assert verification["t"][:, 0].all()
        np.savez_compressed(
            folder / "examples.npz",
            obs=verification["x"].cpu().numpy(),
            labels=labels.T.cpu().numpy(),
            indices=sel.cpu().numpy(),
            outcomes=verification["t"].cpu().numpy(),
            limits=check.env.limits.cpu().numpy(),
            **{
                k: a.cpu().numpy()
                for k, a in zip(("s", "w", "priority"), gather(full, sel), strict=True)
            },
        )
    stats = dict(
        seed=seed,
        total=n,
        valid=int(good.sum()),
        fail=len(bad),
        unavoidable=len(impossible),
        with_post_loss=int((r["post"][::3] > 0).sum()),
        early_eligible=len(moved),
        selected=len(chosen),
        trials=len(chosen) * num * 3,
        corrected=sum(c["valid"] > 0 and c["lead"] == 0 for c in records),
        preventive=sum(c["valid"] > 0 and c["lead"] == 16 for c in records),
        accepted=len(accepted),
        seconds=time.perf_counter() - start,
    )
    write(folder / "stats.json", stats)
    print(stats, flush=True)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        search(OUT / "search")
