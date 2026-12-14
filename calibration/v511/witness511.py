"""Diagnostic only. Reset one short window at the last decision boundary that
leaves 13-16 ticks until the first real loss, bounded by the actual handoff.
No result is used as a training label, an online input or an official score.
"""

from collections import Counter, defaultdict

import torch

from common511 import OUT, csvout, read, rows, csvread
from batch5 import Engine, L
from batch51 import Priority
from branch511 import init
from control511 import CODES
from failures511 import search
from sim511 import banks
from sync511 import inject


def window(bank, items, start, lo, device):
    n = len(items)

    def tensor(x):
        return torch.as_tensor(x, device=device)

    # Preserve prior commands, CD, player action and simulation RNG. Only
    # observe the enemy state once at the new boundary. No later corrections.
    e = Priority([], n, bank=bank, device=device, auto=False, horizon=736)
    e.reset(tensor([a["id"] for a, _, _ in items]))
    for j in range(start // 4):
        calls = [x["decisions"][j] for _, x, _ in items]
        e.choose(tensor([c["swap"] for c in calls]))
        e.step(tensor([c["category"] for c in calls]))
    init = [(x["frames"][start - 1] if start else x["initial"]) for _, x, _ in items]
    calls = [x["decisions"][start // 4 : start // 4 + 4] for _, x, _ in items]
    assert not e.harms.any() and not e.deaths.any() and all(len(c) == 4 for c in calls)
    arena = inject(e.engine.save(), init, "visible")
    for k, hp in enumerate((L.BHP, L.HP2)):
        arena[0][:, hp] = tensor([round(x["actors"][k]["hp"]) for x in init])
    arena[2].copy_(tensor([q[0]["prior"] for q in calls]))
    e.engine.load(arena)
    e.obs.copy_(tensor([q[0]["obs"] for q in calls]))
    e.age.copy_(tensor([q[0]["age"] for q in calls]))
    state = e.save()
    reg = Engine(n, device, repeat=4)
    reg.load(arena)
    trace, key = [], []
    for j in range(4):
        q = [xs[j] for xs in calls]
        trace.append(reg.tick(tensor([d["code"] for d in q])).clone())
        # Fix recorded target order, and use only the original low-level
        # network. If its commands drift to safety, avoid a causal claim.
        e.choose(e.engine.slots != tensor([d["selected"] for d in q]))
        a = lo(e.obs).argmax(1)
        key.append(a)
        e.step(a)
    replay = torch.cat(trace, 1).cpu().tolist()
    key = torch.stack(key, 1).cpu().tolist()
    result = []
    for i, (t, raw, hit) in enumerate(items):
        truth = raw["frames"][hit - 1]
        actors = {a["id"]: k for k, a in enumerate(init[i]["actors"])}
        source = sorted({actors.get(z[0], -1) for z in truth["contacts"] if z[2] > 0})
        pred = [
            (start + j, k) for j, f in enumerate(replay[i], 1) for k in (0, 1) if f[19 + 11 * k] > 0
        ]
        first = pred[0][0] if pred else None
        reproduced = bool(
            first and abs(first - hit) <= 2 and any(k in source and u == first for u, k in pred)
        )
        opened = calls[i][0]
        assert (opened["choices"][0] != opened["choices"][1]) == opened["changes_key"]
        result.append(
            dict(
                id=t["id"],
                name=t["name"],
                arm=t["arm"],
                lead=t["lead"],
                rep=t["rep"],
                start=start,
                first=hit,
                source=source,
                first_sim=first,
                first_sim_source=[k for u, k in pred if u == first],
                reproduced=reproduced,
                first_amount=truth["loss"],
                observed_keys=[d["code"] for d in calls[i]],
                same_order_low=[CODES[a] for a in key[i]],
                same_order_loss=int(e.harms[i]),
                recorded_loss=sum(f["loss"] for f in raw["frames"][start : start + 16]),
                replay_loss=sum(f[19] + f[30] for f in replay[i]),
                same_choices=sum(not d["changes_key"] for d in calls[i][: (hit - start + 3) // 4]),
                decisions_to_hit=(hit - start + 3) // 4,
                cd=round(opened["obs"][72] * 42),
            )
        )
    search(state, result, lo, device)
    for r in result:
        if not r["reproduced"]:
            r["attribution"] = "unmatched"
        elif not r["same_order_loss"]:
            assert r["high_safe"]
            r["attribution"] = "same_order_safe_in_replay"
        else:
            r["attribution"] = r["class"]
        if r["replay_loss"]:
            assert r["observed_keys"] != r["low_example"]
    return result


@torch.no_grad()
def localize(out, packages, device):
    lo, _ = init(device)
    results = []
    for stage, (trials, raw, _) in packages.items():
        bank, _ = banks(stage, device)
        batches = defaultdict(list)
        for t in trials:
            s = t["summary"]
            if s["technical"] or not s["loss"]:
                continue
            data = raw[t["id"]]
            hit = next(i for i, f in enumerate(data["frames"], 1) if f["loss"])
            start = max(0, ((hit - 1) // 4 - 3) * 4)
            batches[start].append((t, data, hit))
        for start, items in sorted(batches.items()):
            result = window(bank, items, start, lo, device)
            results.extend(dict(stage=stage, **r) for r in result)
    print("Reconstructed loss windows", Counter((r["stage"], r["attribution"]) for r in results))
    csvout(out / "live-windows.csv", results)


def standalone(device):
    """Run against the immutable raw files after the main session audit."""
    dest = OUT / "results"
    packages = {}
    for name in ("timing", "exam"):
        ts = read(OUT / name / "session.json")["trials"]
        raw = {}
        for t in ts:
            if t["summary"]["technical"] or not t["summary"]["loss"]:
                continue
            data = rows(OUT / name / t["file"])
            raw[t["id"]] = dict(
                initial=next(x for x in data if x["kind"] == "initial"),
                frames=[x for x in data if x["kind"] == "frame"],
                decisions=[x for x in data if x["kind"] == "decision"],
            )
        packages[name] = (ts, raw, None)
        csvout(
            dest / (name + "-differences.csv"),
            [q for q in csvread(dest / "differences.csv") if q["stage"] == name],
        )
    localize(dest, packages, device)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        standalone("cuda")
