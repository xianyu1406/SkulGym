"""Offline paired experiments. Restore the physical state immediately before each dash."""

import gzip
import json
from contextlib import nullcontext
from unittest.mock import patch

import evaluate
import numpy as np
import torch
from design import CFG, OUT, write
from evaluate import simulate
from judge import read
from seal4 import verify

from skulgym.duel.core import Engine


def cpu_prepare(cases, device, backend, vary, seed):
    """Replay the CUDA random draws on CPU. Run every preparation frame anew."""
    spec = read(OUT / "results/speeds.json")
    assert device == "cpu" and vary and seed == spec["seed"] and len(cases) == len(spec["speeds"])
    e = Engine(len(cases), device, backend, 1, seed)
    e.w[:, [7, 17]] = torch.tensor(spec["speeds"], dtype=torch.int32)
    steps = torch.tensor([len(c["keys"]) for c in cases])
    length = int(steps.max())
    seq = torch.tensor([c["keys"] + [0] * (length - len(c["keys"])) for c in cases]).T
    for j, code in enumerate(seq):
        e.tick(code, (steps > j).int())
    e.lock()
    return e.save()


def attribution(frame, slot):
    return dict(
        harm=int(frame[:, 19].sum() + frame[:, 30].sum()),
        dodges=int(frame[:, 18].sum() + frame[:, 29].sum()),
        damage=int(frame[:, 15 + slot * 11].sum()),
        strikes=int(frame[:, 16].sum() + frame[:, 27].sum()),
    )


def branches(rows, initial, device):
    n = len(rows)
    e = Engine(n, device, repeat=4)
    e.load(tuple(torch.as_tensor(t, device=device) for t in initial))
    commands = torch.tensor(
        [r["actions"] + [0] * (90 - len(r["actions"])) for r in rows],
        dtype=torch.long,
        device=device,
    )
    changes = []
    for k in range(90):
        a = commands[:, k]
        if any(k < len(r["actions"]) and r["actions"][k] in (6, 7, 8) for r in rows):
            changes.append((k, e.save()))
        e.tick(a)
    if not changes:
        return []
    # All branches retain the recorded future inputs. Remove one press, not the held direction.
    pairs = []
    states = [[], [], []]
    future = []
    for k, s in changes:
        for i, row in enumerate(rows):
            if k >= len(row["actions"]) or row["actions"][k] not in (6, 7, 8):
                continue
            key = row["actions"][k]
            for j in range(3):
                states[j].append(s[j][i])
            fixed = row["actions"][k : k + 6]
            future.append(fixed + [0] * (6 - len(fixed)))
            pairs.append(
                dict(
                    id=row["id"],
                    policy=row["policy"],
                    case=row["name"],
                    exam=row["exam"],
                    rep=row["rep"],
                    frame=k * 4 + 1,
                    slot=row["slot"],
                    key=key,
                    horizon=min(24, len(row["frames"]) - k * 4),
                    confirmed=any(c[1] == k * 4 + 1 for c in row["summary"]["confirmed_times"]),
                )
            )
    e = Engine(len(pairs), device, repeat=1)
    snap = tuple(torch.stack(v) for v in states)
    act = torch.tensor(future, device=device)
    duration = torch.tensor([p["horizon"] for p in pairs], device=device)
    # Reconstruct at 1 Hz input resolution per logical frame, including releases.
    for branch in ("original", "without"):
        e.load(snap)
        logs = []
        for f in range(24):
            code = act[:, f // 4]
            if f % 4:
                code = torch.where((code >= 6) & (code <= 8), 0, code % 3)
            if branch == "without" and f == 0:
                code = code % 3
            logs.append(e.tick(code, (duration > f).int()).clone())
        chunks = torch.cat(logs, dim=1).cpu().numpy()
        for p, y in zip(pairs, chunks, strict=True):
            p[branch] = attribution(y, p["slot"])
            if branch == "original":
                r = next(x for x in rows if x["id"] == p["id"])
                t = p["frame"] - 1
                assert p[branch]["harm"] == sum(
                    q["loss"] for q in r["frames"][t : t + p["horizon"]]
                )
    return pairs


def run(out, device="cpu"):
    verify()
    out.mkdir(parents=True, exist_ok=True)
    protocol = read(CFG / "exams.json")
    order = read(OUT / "order.json")
    actor = dict(np.load(OUT / "model/actor.npz", allow_pickle=False))
    all_rows = []
    pairs = []
    for name in protocol["policies"]:
        specs = sorted(
            [r for r in order if r["policy"] == name], key=lambda t: (t["rep"], t["name"])
        )
        cases = [r["start"] for r in specs]
        # This is a single-process offline CLI. Only substitute the input sampler,
        # because torch CPU and CUDA generators have different algorithms.
        with patch.object(evaluate, "prepare", cpu_prepare) if device == "cpu" else nullcontext():
            batch, bank = simulate(
                cases, [name] * len(cases), actor, 4, device=device, seed=8001, random=True
            )
        assert bank[1][:, [7, 17]].tolist() == read(OUT / "results/speeds.json")["speeds"]
        # The shared seed and stable case ordering pair simulator initial states.
        for r, spec in zip(batch, specs, strict=True):
            r["id"] = spec["id"]
            r["rep"] = spec["rep"]
            assert r["name"] == spec["name"]
        if name in ("ppo", "guard"):
            pairs.extend(branches(batch, bank, device))
        all_rows.extend(batch)
    all_rows.sort(key=lambda x: x["id"])
    with gzip.open(out / "simulation.jsonl.gz", "wt", encoding="utf8") as f:
        for r in all_rows:
            f.write(json.dumps(r, separators=(",", ":")) + "\n")
    write(out / "counterfactuals.json", pairs)
    write(
        out / "simulation.json",
        [
            {k: r[k] for k in ("name", "exam", "policy", "id", "rep", "summary", "slot")}
            for r in all_rows
        ],
    )
    print(len(all_rows), "duels", len(pairs), "paired interventions")
    return all_rows


if __name__ == "__main__":
    run(OUT / "recomputed", "cuda")
