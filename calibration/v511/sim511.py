"""Run joint two-target policies and retain the exact pre-command batch."""

import gzip, json
import torch, numpy as np
from defence511 import adapt, add_models
from common511 import CFG, OUT, V51, read, write, csvout, verify
from control511 import models, selection, alternate, CODES
from batch5 import prepare, gather, join, legal, L
from evaluation51 import launch, unpack_trace, cpu_reference_input
from evaluate import init
from score51 import score


def banks(phase, device):
    lock = verify(phase)
    tasks = read(CFG / (phase + ".json"))
    order = read(OUT / (phase + "-order.json"))
    sets = []
    idx = {}
    count = 0
    for rep, seed in enumerate(lock["seeds"], 1):
        for lead in sorted({c["lead"] for c in tasks}):
            part = [c for c in tasks if c["lead"] == lead]
            sets.append(prepare(part, device, seed))
            for i, c in enumerate(part):
                idx[c["hash"], rep] = count + i
            count += len(part)
    return gather(
        join(sets), torch.tensor([idx[t["hash"], t["rep"]] for t in order], device=device)
    ), order


@torch.no_grad()
def run(phase, folder, device="cpu", diff=False):
    bank, order = banks(phase, device)
    nets = models(phase)
    if phase == "exam":
        add_models(nets, OUT / "model")
    n = len(order)
    e = launch(bank, order, device)
    if diff:
        cpu = launch(tuple(v.cpu() for v in bank), order, "cpu", "rust")
    calls = [[] for q in order]
    logs = []
    last = None
    for j in range(0, max(q["limit"] for q in order), 4):
        mask = (~e.done).cpu().numpy()
        if not mask.any():
            break
        if device == "cpu":
            cpu_reference_input(e, last)
            last = e.engine.s[:, L.X].clone()
        obs = e.obs.cpu().numpy().copy()
        slot = e.engine.slots.cpu().tolist()
        age = e.age.cpu().tolist()
        votes = np.zeros(n, bool)
        keys = np.zeros(n, np.int64)
        for i in np.flatnonzero(mask):
            d = selection(obs[i], order[i]["policy"], adapt(order[i], nets), j == 0, age[i])
            votes[i] = d["swap"]
            keys[i] = d["category"]
            b = slot[i]
            k = b ^ int(d["swap"])
            calls[i].append(
                dict(
                    t=j,
                    prior=b,
                    selected=k,
                    active=bool(j and d["swap"]),
                    age=age[i],
                    candidates=[b, 1 - b],
                    chosen_id=k,
                    obs=obs[i].tolist(),
                    **d,
                )
            )
        v = torch.as_tensor(votes, device=device)
        a = torch.as_tensor(keys, device=device)
        e.choose(v)
        expected = obs.copy()
        expected[votes] = alternate(obs[votes])
        np.testing.assert_allclose(e.obs.cpu().numpy(), expected, atol=1e-6)
        x, r, t, u, m = e.step(a)
        logs.append(m["log"].clone())
        if diff:
            cpu.choose(v.cpu())
            x2, r2, t2, u2, z = cpu.step(a.cpu())
            for aa, bb in (
                (z["log"], m["log"]),
                (cpu.engine.s, e.engine.s),
                (cpu.engine.w, e.engine.w),
                (cpu.engine.slots, e.engine.slots),
                (cpu.age, e.age),
                (t, t2),
                (u, u2),
            ):
                assert torch.equal(aa.cpu(), bb.cpu()), j
            torch.testing.assert_close(x.cpu(), x2, atol=1e-5, rtol=1e-5)
            torch.testing.assert_close(r.cpu(), r2)
    log = torch.cat(logs, 1).cpu().numpy()
    s, w, near = [x.cpu().numpy() for x in bank]
    ok = legal(bank).cpu().tolist()
    results = []
    with gzip.open(folder / (phase + "-sim.jsonl.gz"), "wt", encoding="utf8", compresslevel=3) as f:
        for i, q in enumerate(order):
            initial = init(s[i], w[i], 0)
            initial.update(
                cd=int(s[i, L.DCD]) / 42,
                face=int(s[i, L.FACE]),
                window=int(w[i, 9]),
                uses=int(w[i, 18]),
            )
            slot = calls[i][0]["selected"] if calls[i] else int(near[i])
            frames = unpack_trace(log[i], q)
            reason = None if ok[i] else "invalid_start"
            a = score(slot, frames, calls[i], q["limit"], q["lead"], reason)
            out = q | dict(
                slot=slot,
                near=int(near[i]),
                ids=[0, 1],
                summary=a,
                reason=reason,
                speed=[int(w[i, 7]), int(w[i, 17])],
            )
            f.write(
                json.dumps(
                    out | dict(initial=initial, frames=frames, decisions=calls[i]),
                    separators=(",", ":"),
                    allow_nan=False,
                )
                + "\n"
            )
            results.append(out)
    write(folder / (phase + "-sim.json"), results)
    for k in sorted({(r["arm"], r["lead"]) for r in results}):
        a = [t["summary"] for t in results if (t["arm"], t["lead"]) == k]
        print(
            "simulation",
            k,
            len(a),
            [
                sum(x[m] for x in a)
                for m in ("kill", "clean", "loss", "active", "unchanged", "miss", "technical")
            ],
            flush=True,
        )
    return results


if __name__ == "__main__":
    import sys

    run(sys.argv[1], OUT / "results", "cuda", True)
