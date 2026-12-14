"""Match the initial geometry distribution, never use live measurements as simulation inputs."""

import gzip, json
import numpy as np
import torch
from shared5 import CFG, OUT, C41, V41, read, write, rows, verify
from batch5 import join, prepare, gather, legal, rollout, L
from score5 import score
from evaluate import init, unpack


def bank_for(stage, device):
    contract = verify(stage)
    layout = {}
    banks = []
    count = 0
    for label in [stage, "legacy"] if stage == "first" else [stage]:
        pool = read(CFG / f"{label}.json")
        for rep in (1, 2):
            if label == "legacy":
                # Match both published cooldown streams, including new-cold7.
                # Early and original takeovers share a bank row and the seed.
                parts = [([q for q in pool if q["name"].startswith("new-")], 410050 + rep)]
                fallback = [q for q in pool if not q["name"].startswith("new-")]
                # b004 and b017 originally came from a separate 18-row stream.
                parts.append((fallback, read(C41 / "protocol.json")["sim_seeds"][rep - 1]))
            else:
                parts = [(pool, contract["sim_seeds"][rep - 1])]
            for group, seed in parts:
                leads = sorted({q["lead"] for q in group})
                for lead in leads:
                    subset = [q for q in group if q["lead"] == lead]
                    if label == "legacy" and group[0]["name"].startswith("b"):
                        ref = read(C41 / "blind.json")
                        cases = [r | dict(keys=r["keys"][: len(r["keys"]) - lead]) for r in ref]
                        ids = [
                            next(i for i, r in enumerate(ref) if r["name"] == t["name"])
                            for t in subset
                        ]
                    else:
                        cases = subset
                        ids = list(range(len(cases)))
                    bank = prepare(cases, device, seed)
                    for i, t in zip(ids, subset, strict=True):
                        layout[t["hash"], rep] = count + i
                    count += len(cases)
                    banks.append(bank)
    order = read(OUT / f"{stage}-order.json")
    b = gather(
        join(banks), torch.tensor([layout[t["hash"], t["rep"]] for t in order], device=device)
    )
    near = b[2].clone()
    binding = torch.tensor(
        [{"near": 0, "far": 1, "slot0": 2, "slot1": 3}[t["binding"]] for t in order],
        device=device,
        dtype=torch.int32,
    )
    b[2].copy_(torch.where(binding < 2, binding ^ near, binding - 2))
    return b, near, order


def summary(trace, start, limit, lead, ok=True):
    frames = []
    for m in trace:
        if not m[0]:
            break
        r = unpack(m, 0)
        r.update(
            before=int(m[33]),
            after=int(m[34]),
            kills=int(m[35]),
            cd=int(m[36]) / 42,
            window=int(m[37]),
            uses=int(m[38]),
            dealt=[int(m[15]), int(m[26])],
            foreign=[],
        )
        frames.append(r)
    stats = score(start, frames, limit, lead, None if ok else "invalid_start")
    return frames, stats


def simulation(stage, folder, device="cpu", diff=False):
    bank, near, order = bank_for(stage, device)
    trace, x, keys = rollout(
        bank, [q["policy"] for q in order], [q["limit"] for q in order], device, differential=diff
    )
    s, w, slot = (z.cpu().numpy() for z in bank)
    ok = legal(bank).cpu().tolist()
    results = []
    with gzip.open(folder / (stage + "-sim.jsonl.gz"), "wt", encoding="utf8", compresslevel=3) as f:
        for i, (t, y) in enumerate(zip(order, trace, strict=True)):
            initial = init(s[i], w[i], 0)
            initial.update(
                cd=int(s[i, L.DCD]) / 42,
                face=int(s[i, L.FACE]),
                window=int(w[i, 9]),
                uses=int(w[i, 18]),
            )
            frames, a = summary(y, int(slot[i]), t["limit"], t["lead"], ok[i])
            base = t | dict(
                slot=int(slot[i]), near=int(near[i]), speed=[int(w[i, 7]), int(w[i, 17])], summary=a
            )
            decisions = [
                dict(t=j, slot=int(y[j, 33]), obs=x[i, j // 4].tolist(), code=int(keys[i, j // 4]))
                for j in range(0, len(frames), 4)
            ]
            f.write(
                json.dumps(
                    base | dict(initial=initial, frames=frames, decisions=decisions),
                    separators=(",", ":"),
                )
                + "\n"
            )
            results.append(base)
    write(folder / (stage + "-sim.json"), results)
    for k in sorted({(t["split"], t["policy"], t["lead"]) for t in results}):
        r = [t["summary"] for t in results if (t["split"], t["policy"], t["lead"]) == k]
        print(
            k,
            len(r),
            [
                sum(a[z] for a in r)
                for z in ("kill", "clean", "switched", "post_loss", "loss", "miss", "technical")
            ],
            flush=True,
        )
    return results


if __name__ == "__main__":
    import sys

    simulation(sys.argv[1], OUT / "results", "cuda", True)
