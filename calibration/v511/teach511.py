"""Find robust, controlled edits. Training sees only development snapshots and public choices."""

from collections import Counter
import time, random
import numpy as np
import torch
from common511 import CFG, OUT, read, write, csvread, csvout, keyhash
from branch511 import opening_bank, action, init
from batch5 import L, legal, gather, join, Engine
from batch51 import Priority
from skulgym.priority.env import alternatives
from calibration.v4.train import FastStep
from design51 import base_state, point

SEEDS = (81321, 165335, 194718)


# A single deployment envelope, defined before the holdout is opened.
def exposed(x):
    return (
        (x[:, 72] > 0)
        & (x[:, 2] == 0)
        & (x[:, 4] == 0)
        & (x[:, 5] == 0)
        & (x[:, 12] > 0)
        & (x[:, 24] > 0)
        & (((x[:, 18] > 0) & (x[:, 15] < 0.62)) | ((x[:, 30] > 0) & (x[:, 27] < 0.62)))
    )


def safe_subset(cases, banks, lead):
    # Reject samples that would coincide with any reserved time or observation cluster.
    deleted = set()
    refs = read(CFG / "validation.json") + read(CFG / "blind.json") + read(CFG / "timing.json")
    banned = {t["hash"] for t in refs}
    centers = np.array([point(t["state"]) for t in refs if "state" in t])
    for bank in banks:
        s, w = bank[0].cpu().numpy(), bank[1].cpu().numpy()
        valid = legal(bank).cpu().tolist()
        for i, q in enumerate(cases):
            if not valid[i] or keyhash(q["keys"][: len(q["keys"]) - lead]) in banned:
                deleted.add(i)
                continue
            if (abs(centers - point(base_state(s[i], w[i]))) < 1).all(1).any():
                deleted.add(i)
    return deleted


def commands(high, device):
    if high:
        ix = torch.arange(16, device=device)
        return torch.stack([ix // 2**j % 2 for j in range(4)])
    # All 81 movement-only sequences plus 1-3 movement windows followed by frozen actions.
    seq = [[-1] * 4]
    for n in range(1, 5):
        for k in range(3**n):
            seq.append([k // 3**j % 3 for j in range(n)] + [-1] * (4 - n))
    return torch.tensor(seq, device=device).T


@torch.no_grad()
def roll(bank, lo, hi, high=False, lead=0):
    device = bank[0].device
    seq = commands(high, device)
    if high:
        seq = torch.cat([-torch.ones_like(seq[:, :1]), seq], 1)
    n = len(bank[0])
    m = seq.shape[1]
    e = Priority([], n * m, bank=bank, device=device, auto=False, horizon=720 + lead)
    e.reset(torch.arange(n, device=device).repeat_interleave(m))
    step = FastStep(e, True)
    trace = []
    actions = []
    history = []
    changed = []
    windows = []
    attempted = []
    for j in range((720 + lead) // 4):
        v, a, k, b = action(e, lo, hi)
        if j < 4:
            proposed = seq[j].repeat(n)
            if high:
                v = torch.where(proposed >= 0, proposed.bool(), v) & e.available()
                a = torch.where(v, b, k)
            else:
                correct = (proposed >= 0) & exposed(e.obs) & ~e.done
                a = torch.where(correct, proposed, a)
            attempted.append(e.available().view(n, m))
            windows.append(exposed(e.obs).view(n, m))
            changed.append((a != torch.where(v, b, k)).view(n, m))
            actions.append(a.view(n, m))
        e.choose(v)
        if j < 4:
            history.append(e.obs.clone().view(n, m, 80))
        _, _, _, _, info = step(a)
        trace.append(
            torch.stack(
                (
                    info["loss"],
                    info["clean"],
                    info["killed"],
                    info["miss"],
                    info["elapsed"],
                    ((a >= 6) & (info["elapsed"] > 0)),
                    (info["log"][:, :, 6] == 7).sum(1),
                ),
                1,
            )
        )
        if j % 24 == 23 and bool(e.done.all()):
            break
    return (
        torch.stack(trace).sum(0).view(-1, 3, m, 7),
        torch.stack(history, 2).view(-1, 3, m, 4, 80),
        torch.stack(actions, 2).view(-1, 3, m, 4),
        torch.stack(changed, 2).view(-1, 3, m, 4),
        torch.stack(windows, 2).view(-1, 3, m, 4),
        seq,
    )


def group_ids(ref):
    return {
        k: [i for i, c in enumerate(ref) if Counter(c)[k] >= 2]
        for k in ("priority", "controls", "late")
    }


@torch.no_grad()
def teach(folder):
    if folder.exists():
        raise FileExistsError(folder)
    folder.mkdir()
    tic = time.perf_counter()
    lo, hi = init("cuda")
    tasks = read(CFG / "train.json")
    flags = [[] for _ in tasks]
    for q in csvread(OUT / "results/failure-classes.csv"):
        flags[int(q["index"]) % len(tasks)].append(q["kind"])
    groups = group_ids(flags)
    banks = {}
    eligible = {}
    raw = []
    examples = []
    labels = []
    tags = []
    for lead in (0, 8, 16):
        b = [opening_bank(tasks, "cuda", s, lead) for s in SEEDS]
        eligible[lead] = safe_subset(tasks, b, lead)
        banks[lead] = tuple(torch.stack(v, 1).flatten(0, 1) for v in zip(*b, strict=True))
    for kind, lead in (("priority", 0), ("controls", 0), ("late", 8), ("late", 16)):
        keep = [i for i in groups[kind] if i not in eligible[lead]]
        seq_info = []
        for begin in range(0, len(keep), 96):
            subset = keep[begin : begin + 96]
            ids = torch.tensor([3 * i + j for i in subset for j in range(3)], device="cuda")
            result, x, cmd, edit, eligible_at, seq = roll(
                gather(banks[lead], ids), lo, hi, kind == "priority", lead
            )
            ok = (result[:, :, :, 1] > 0).all(1)
            # Require clean joint kills across all draws. Minimize edits before optimizing speed.
            cost = (result[:, :, :, 4] + 8 * result[:, :, :, 3] + 2 * result[:, :, :, 5]).sum(
                1
            ) + edit.sum((1, 3)) * 24
            best = cost.masked_fill(~ok, 10**8).argmin(1)
            for i, idx in enumerate(subset):
                original = result[i, :, 0]
                chosen = int(best[i])
                valid = int(ok[i].sum())
                safe = bool(original[:, 1].all())
                accepted = bool(valid and not safe and kind != "priority")
                item = dict(
                    task=tasks[idx]["name"],
                    index=idx,
                    kind=kind,
                    lead=lead,
                    hash=keyhash(tasks[idx]["keys"][: len(tasks[idx]["keys"]) - lead]),
                    candidates=ok.shape[1] - 1,
                    robust=valid,
                    original=original.tolist(),
                    unchanged_safe=safe,
                    supervise=accepted,
                    candidate=seq[:, chosen].tolist() if valid else [],
                    edited=edit[i, :, chosen].tolist() if valid else [],
                    result=result[i, :, chosen].tolist() if valid else [],
                    actions=cmd[i, :, chosen].tolist() if valid else [],
                )
                raw.append(item)
                seq_info.append(item)
                if kind == "priority" or not valid:
                    continue
                # If the original earlier trajectory already succeeds on all draws,
                # teach its preventive movement as a pass-through anchor.
                use = chosen if accepted else 0
                visible = eligible_at[i, :, use]
                if not visible.any():
                    continue
                history = x[i, :, use]
                y = torch.where(edit[i, :, use], cmd[i, :, use] + 1, 0)
                examples.append(history[visible].cpu().numpy())
                labels.append(y[visible].cpu().numpy())
                tags.extend([[idx, lead]] * int(visible.sum()))
        print(
            kind,
            lead,
            len(seq_info),
            "unchanged clean",
            sum(t["unchanged_safe"] for t in seq_info),
            "rescue",
            sum(bool(t["robust"]) and not t["unchanged_safe"] for t in seq_info),
            flush=True,
        )
    # Add naturally successful, independent development states for pass-through regularization.
    anchor = [i for i, c in enumerate(flags) if not c and i not in eligible[0]]
    ids = torch.tensor([3 * i + j for i in anchor for j in range(3)], device="cuda")
    e = Priority([], len(ids), device="cuda", bank=banks[0], auto=False)
    e.reset(ids)
    a_x = []
    a_mask = []
    for j in range(4):
        v, a, _, _ = action(e, lo, hi)
        a_mask.append(exposed(e.obs))
        e.choose(v)
        a_x.append(e.obs.clone())
        e.step(a)
    x = torch.stack(a_x, 1)
    mask = torch.stack(a_mask, 1) & (e.harms == 0)[:, None]
    anchors = x[mask].cpu().numpy()
    if len(anchors):
        examples.append(anchors)
        labels.append(np.zeros(len(anchors), np.int64))
        tags.extend([[-1, 0]] * len(anchors))
    x = np.concatenate(examples)
    y = np.concatenate(labels)
    np.savez_compressed(folder / "demonstrations.npz", x=x, y=y, source=np.asarray(tags))
    write(folder / "edits.json", raw)
    stats = dict(
        seeds=SEEDS,
        screen="same category in >=2/3 simulations; legal all three; all three must finish clean for demonstration",
        stable_high=sum(
            r["kind"] == "priority" and not r["unchanged_safe"] and r["robust"] > 0 for r in raw
        ),
        stable_low=sum(r["kind"] == "controls" and r["supervise"] for r in raw),
        earlier=sum(r["kind"] == "late" and r["supervise"] for r in raw),
        checked=len(raw),
        branches=sum(3 * (r["candidates"] + 1) for r in raw),
        labels=np.bincount(y, minlength=4).tolist(),
        elapsed=time.perf_counter() - tic,
    )
    write(folder / "stats.json", stats)
    print(stats)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        teach(OUT / "teacher")
