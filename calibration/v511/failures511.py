"""Offline-only classification. Search at the beginning of a 16-frame risk window.
A real trajectory is never called impossible on the basis of a simulator result.
"""

import torch
import numpy as np
from common511 import OUT, read, rows, csvout
from branch511 import init, options
from batch51 import Priority
from batch5 import Engine, gather, L
from teacher51 import pack
from sim511 import banks
from control511 import CODES


def before_loss(phase, sim, device):
    bank, _ = banks(phase, device)
    targets = []
    for t in sim:
        if not t["summary"]["loss"]:
            continue
        hurt = next(k for k, r in enumerate(t["frames"], 1) if r["loss"] > 0)
        # Starts on a decision boundary; the first loss lies within 16 ticks.
        start = max(0, (hurt - 1) // 4 - 3)
        targets.append((t, hurt, start))
    n = len(targets)
    b = gather(bank, torch.tensor([t["id"] for t, j, h in targets], device=device))
    env = Priority([], n, device=device, auto=False, bank=b, horizon=736)
    env.reset(torch.arange(n, device=device))
    env.limits.copy_(torch.tensor([t["limit"] for t, h, k in targets], device=device))
    saved = []
    indices = []
    for step in range(max(k for t, h, k in targets) + 1):
        ready = [i for i, (r, h, k) in enumerate(targets) if step == k]
        if ready:
            sel = torch.tensor(ready, device=device)
            state = pack(env.save(), sel)
            np.testing.assert_allclose(
                state["history"]["obs"].cpu().numpy(),
                [targets[i][0]["decisions"][step]["obs"] for i in ready],
                atol=1e-5,
            )
            assert not state["history"]["harms"].any()
            saved.append(state)
            indices.extend(ready)
        entries = [q["decisions"][step] if step < k else {} for q, h, k in targets]
        env.choose(torch.tensor([d.get("swap", False) for d in entries], device=device))
        env.step(torch.tensor([d.get("category", 0) for d in entries], device=device))
    snapshot = dict(
        arena=tuple(torch.cat(v) for v in zip(*(q["arena"] for q in saved), strict=True)),
        history={
            name: torch.cat([q["history"][name] for q in saved]) for name in saved[0]["history"]
        },
        rng=saved[0]["rng"],
    )
    return snapshot, [targets[i] for i in indices]


@torch.no_grad()
def search(state, records, lo, device):
    n = len(records)
    for radix, name in ((2, "high"), (9, "low"), (3, "movement")):
        count = radix**4
        block = 8 if device == "cuda" else 4
        for start in range(0, n, block):
            size = min(block, n - start)
            ix = torch.arange(start, start + size, device=device).repeat_interleave(count)
            seq = options(radix, size, device)
            if radix == 2:
                e = Priority(
                    [], len(ix), bank=state["arena"], device=device, auto=False, horizon=736
                )
                e.load(pack(state, ix))
                keys = []
                for key in seq:
                    e.choose(key.bool())
                    a = lo(e.obs).argmax(1)
                    keys.append(a)
                    e.step(a)
                harm = e.harms
                seq = torch.stack(keys)
            else:
                engine = Engine(len(ix), device, repeat=4)
                engine.load(state["arena"], ix)
                codes = torch.tensor(CODES, device=device)
                for a in seq:
                    engine.tick(codes[a])
                harm = 100 - engine.s[:, L.HP]
            for j, v in enumerate(harm.reshape(size, count).cpu()):
                k = int(v.argmin())
                records[start + j][name + "_safe"] = int((v == 0).sum())
                records[start + j][name + "_min"] = int(v[k])
                records[start + j][name + "_example"] = (
                    [CODES[q] for q in seq[:, j * count + k].tolist()] if not v[k] else []
                )
    for r in records:
        r["class"] = "priority" if r["high_safe"] else "controls" if r["low_safe"] else "late"
        if r["high_safe"]:
            assert r["low_safe"]


@torch.no_grad()
def run(folder, device):
    lo, _ = init(device)
    result = []
    for phase in ("timing", "exam"):
        sim = rows(folder / (phase + "-sim.jsonl.gz"))
        state, targets = before_loss(phase, sim, device)
        records = []
        for r, h, k in targets:
            seq = r["decisions"][k : k + 4]
            records.append(
                dict(
                    stage=phase,
                    id=r["id"],
                    case=r["name"],
                    arm=r["arm"],
                    rep=r["rep"],
                    lead=r["lead"],
                    first_sim_hurt=h,
                    intervene_tick=k * 4,
                    original=[d["code"] for d in seq],
                    cd=round(seq[0]["obs"][72] * 42),
                    alternative_keys=sum(d["changes_key"] for d in seq),
                )
            )
        search(state, records, lo, device)
        result += records
    csvout(folder / "simulated-failures.csv", result)
    print("classified", len(result), "matched simulator failures")
    return result


if __name__ == "__main__":
    run(OUT / "results", "cuda")
