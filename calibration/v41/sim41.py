"""Independent closed-loop evaluation. Policy binding is fixed before first inference."""

import gzip, json
import numpy as np
import torch
from common41 import CFG, OLD, OUT, read, write
from batch41 import prepare, paired, legal, Duel, OldDuel, L
from evaluate import init, unpack
from online41 import CODES, inference, rule
from grading import grade
from seal41 import verify, POLICIES


def models():
    return {
        k: dict(
            np.load((OUT / "model" if k == "agent" else OLD / k) / "actor.npz", allow_pickle=False)
        )
        for k in ("agent", "model", "ppo4")
    }


def initial_obs(bank, i):
    s, w, j = bank
    slot = int(j[i])
    initial = init(s[i], w[i], slot)
    initial.update(
        face=int(s[i, L.FACE]), cd=int(s[i, L.DCD]) / 42, window=int(w[i, 9]), uses=int(w[i, 18])
    )
    return initial


def codes(policy, x, net, extra):
    if policy == "guard":
        return np.array([rule(v) for v in x], np.int64)
    if policy != "agent":
        x = x[:, :72]
    elif not extra:
        x = x.copy()
        x[:, 72:] = 0
    return np.asarray(CODES)[inference(net[policy], x).argmax(1)]


@torch.no_grad()
def roll(bank, policy, net, extra, old=False, device="cpu", detailed=True):
    size = len(bank[0])
    env = (OldDuel if old else Duel)([], size, device=device, bank=bank, auto=False)
    x = env.reset(torch.arange(size, device=device))
    out = []
    signals = []
    keys = []
    vocab = torch.tensor([CODES.index(k) if k in CODES else -1 for k in range(12)], device=device)
    for k in range(90):
        features = x.cpu().numpy().copy()
        if old and policy == "agent":
            raise ValueError("no extra features in V4")
        action = codes(policy, features, net, extra)
        if detailed:
            signals.append(features)
            keys.append(action)
        x, _, _, _, info = env.step(vocab[torch.as_tensor(action, device=device)])
        out.append(info["log"].clone())
    trace = torch.cat(out, 1).cpu().numpy()
    data = tuple(q.cpu().numpy() for q in bank)
    ok = legal(bank).cpu().tolist()
    for i, log in enumerate(trace):
        slot = int(data[2][i])
        initial = initial_obs(data, i)
        ticks = [unpack(r, slot) for r in log if r[0]]
        result = grade(initial, ticks, "", None if ok[i] else "invalid_binding")
        for k in ("kill", "clean", "b1", "full", "chain_any", "clean_counter", "active_evade"):
            if not ok[i]:
                result[k] = False
        d = dict(
            slot=slot,
            initial=initial,
            summary=result,
            prefix_valid=ok[i],
            speed=[int(data[1][i, j]) for j in (7, 17)],
        )
        if detailed:
            d.update(
                frames=ticks,
                decisions=[
                    dict(t=j * 4, code=int(keys[j][i]), obs=signals[j][i].tolist())
                    for j in range((len(ticks) + 3) // 4)
                ],
            )
        yield d


def simulation(folder, device="cpu"):
    lock = verify()
    net = models()
    q = read(CFG / "blind.json")
    protocol = read(CFG / "protocol.json")
    order = read(OUT / "order.json")
    index = {(v["name"], v["rep"], v["binding"], v["policy"]): v for v in order}
    names = [
        (c["name"], rep + 1, b)
        for rep in range(protocol["reps"])
        for c in q
        for b in ("near", "far")
    ]
    for old in (False, True):
        packs = [paired(prepare(q, device=device, seed=z, old=old)) for z in protocol["sim_seeds"]]
        bank = tuple(torch.cat(v) for v in zip(*packs, strict=True))
        label = "original" if old else "simulation"
        data = []
        with gzip.open(folder / (label + ".jsonl.gz"), "wt", encoding="utf8", compresslevel=4) as f:
            for policy in POLICIES:
                if old and policy == "agent":
                    continue
                played = roll(bank, policy, net, lock["extra"], old, device)
                for prefix, g in zip(names, played, strict=True):
                    r = index[(*prefix, policy)] | g
                    f.write(json.dumps(r, separators=(",", ":"), allow_nan=False) + "\n")
                    data.append({k: v for k, v in r.items() if k not in ("frames", "decisions")})
        data.sort(key=lambda t: t["id"])
        write(folder / (label + ".json"), data)
        print(
            label,
            [
                (
                    p,
                    sum(t["summary"]["clean"] for t in data if t["policy"] == p),
                    sum(t["summary"]["miss"] for t in data if t["policy"] == p),
                )
                for p in POLICIES
            ],
            flush=True,
        )


if __name__ == "__main__":
    import sys

    simulation(OUT / "results", "cuda" if "--cuda" in sys.argv else "cpu")
