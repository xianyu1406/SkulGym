"""Counterfactual macro choices only. Restores all history and RNG, scores both continuations."""

from common51 import OUT, ROOT, CFG, read, write, csvout, keyhash
from batch51 import Batch, low_actor
from batch5 import prepare, gather, L, legal
from skulgym.priority.env import pair_features
from design51 import point, base_state
import numpy as np
import torch, time

SEED = 461113
AT = (0, 3, 7, 12, 18, 24, 31)
K = 5


def perturb(q, i):
    keys = q["keys"].copy()
    if i == 1:
        keys = keys[:-1]
    elif i == 2:
        keys += [0, 0]
    elif i in (3, 4):
        # A real, one-tick left/right tap before release, not an edit of the facing field.
        keys[-2] = 1 if i == 3 else 2
    return {"keys": keys, "hash": keyhash(keys)}


def variants(device):
    cases = read(CFG / "train.json")
    reserved = read(CFG / "blind.json") + read(CFG / "val.json")
    keys = {q["hash"] for q in reserved}
    ref = np.array([point(q["state"]) for q in reserved])
    draws = []
    seen = []
    for k in range(K):
        programs = [perturb(q, k) for q in cases]
        b = prepare(programs, device, seed=SEED + 71 * k)
        draws.append((b[0], b[1], draws[0][2] if k else b[2]))
        s, w, _ = [z.cpu().numpy() for z in b]
        valid = legal(b).cpu().numpy()
        for i, p in enumerate(programs):
            if p["hash"] in keys or (abs(ref - point(base_state(s[i], w[i]))) < 1).all(1).any():
                valid[i] = False
        seen.append(valid)
    ids = np.flatnonzero(np.stack(seen).all(0))
    bank = tuple(torch.stack(v, 1)[ids].flatten(0, 1) for v in zip(*draws, strict=True))
    return [cases[i] for i in ids], bank


def decisions(totals):
    """A vote needs four of five perturbations and no safety regression in any draw."""
    # [case, draw, keep/swap, metrics]
    a, b = totals[:, :, 0], totals[:, :, 1]
    safety = (
        (a[:, :, 0] - b[:, :, 0]) * 10000
        + (a[:, :, 1] - b[:, :, 1]) * 1000
        + (b[:, :, 2] - a[:, :, 2]) * 10
        + (b[:, :, 3] - a[:, :, 3])
    )
    speed = b[:, :, 4] - a[:, :, 4] + 6 * (b[:, :, 5] - a[:, :, 5]) + 2 * (b[:, :, 6] - a[:, :, 6])

    def preferred(direction):
        harm = safety * direction
        gain = speed * direction
        support = (harm > 0) | ((harm == 0) & (gain >= 4))
        return (
            (harm >= 0).all(1)
            & (support.sum(1) >= 4)
            & ((harm > 0).any(1) | (gain.float().mean(1) >= 6))
        )

    keep = preferred(1)
    swap = preferred(-1)
    near_tie = (safety == 0).all(1) & (speed.abs().max(1).values <= 5)
    return keep, swap, near_tie, safety, speed


def pack(history, ids):
    return {
        "arena": gather(history["arena"], ids),
        "rng": history["rng"],
        "history": {k: v.index_select(0, ids) for k, v in history["history"].items()},
    }


def branch(runner, state, count):
    dev = runner.device
    e = runner.env
    even = torch.arange(count * K, device=dev).repeat_interleave(2)
    e.load(pack(state, even))
    swap = torch.arange(len(even), device=dev) % 2 == 1
    e.choose(swap)
    total = torch.zeros(len(even), 8, device=dev, dtype=torch.long)
    for j in range(180):
        a = runner.low(e.obs).argmax(1)
        if j == 0:
            first = a.clone()
        _, _, _, _, m = runner.step(a)
        alive = m["elapsed"] > 0
        total += torch.stack(
            (
                m["killed"],
                m["clean"],
                m["loss"],
                m["loss"] if j < 4 else torch.zeros_like(m["loss"]),
                m["elapsed"],
                m["miss"],
                (a >= 6) & alive,
                (m["log"][:, :, 15].gt(0) & m["log"][:, :, 26].gt(0)).sum(1),
            ),
            1,
        )
        if j % 18 == 17 and bool(e.done.all()):
            break
    return total.reshape(count, K, 2, 8), first.reshape(count, K, 2)


@torch.no_grad()
def generate(folder, device="cuda"):
    tic = time.perf_counter()
    folder.mkdir(exist_ok=True, parents=True)
    if any(folder.iterdir()):
        raise FileExistsError(folder)
    cases, bank = variants(device)
    n = len(cases)
    source = Batch(bank, device=device)
    e = source.env
    e.reset(source.ix)
    high = []
    obs = []
    labels = []
    strength = []
    outcomes = []
    keydata = []
    catalog = []
    tapes = []
    cursor = 0
    print(n, "legal five-draw programs", flush=True)
    for j in range(max(AT) + 1):
        if j in AT:
            mask = (e.available() & (e.harms == 0)).reshape(n, K).all(1)
            sel = mask.nonzero().flatten()
            size = len(sel)
            if not size:
                continue
            ids = (sel[:, None] * K + torch.arange(K, device=device)).flatten()
            envstate = pack(e.save(), ids)
            x = e.obs.index_select(0, ids)
            obs.append(x.cpu().numpy().reshape(size, K, 80))
            z = pair_features(x, e.time[ids] == 0, e.age[ids])
            high.append(z.cpu().numpy().reshape(size, K, 2, 52))
            # Reuse original history and generate exactly two alternatives on each snapshot.
            totals = []
            keys = []
            for pre in range(0, size, 1000):
                r = min(1000, size - pre)
                sub = pack(envstate, torch.arange(pre * K, (pre + r) * K, device=device))
                runner = Batch(sub["arena"], n=r * K * 2, device=device)
                v, f = branch(runner, sub, r)
                totals.append(v)
                keys.append(f)
            outcomes.append(torch.cat(totals).cpu().numpy())
            keydata.append(torch.cat(keys).cpu().numpy())
            keep, swap, tie, safety, gain = decisions(torch.cat(totals))
            direction = swap.long()
            # Exact/near draws teach inertia only at mid-battle. Ambiguous openings have weight 0.
            weight = (keep | swap).float() * (1 + 0.6 * (safety != 0).any(1).float())
            if j:
                weight += tie.float() * 0.12
            labels.append(direction.cpu().numpy())
            strength.append(weight.cpu().numpy())
            for i, p in enumerate(sel.tolist()):
                catalog.append(
                    dict(
                        index=cursor + i,
                        case=cases[p]["name"],
                        hash=cases[p]["hash"],
                        group=cases[p]["group"],
                        tick=4 * j,
                        initial=int(bank[2][p * K]),
                        slot=int(envstate["arena"][2][i * K]),
                        votes=int((safety[i] < 0).sum()) - int((safety[i] > 0).sum()),
                        average_frame_cost_difference=float(gain[i].float().mean()),
                        outcome=(
                            "swap"
                            if swap[i]
                            else "keep"
                            if keep[i]
                            else "tie"
                            if tie[i]
                            else "ambiguous"
                        ),
                        weight=float(weight[i]),
                        changed_draws=int((keydata[-1][i, :, 0] != keydata[-1][i, :, 1]).sum()),
                    )
                )
            # Full snapshot arrays. Tensor columns are indexed by (index,draw); no policy reads this catalog.
            for key, val in zip(("s", "w", "slot"), envstate["arena"], strict=True):
                tapes.append((key, val.cpu().numpy()))
            for key, val in envstate["history"].items():
                tapes.append(("history_" + key, val.cpu().numpy()))
            print(
                "tick",
                j * 4,
                size,
                "stable",
                int(keep.sum()),
                int(swap.sum()),
                "ties",
                int(tie.sum()),
                flush=True,
            )
            cursor += size
        if j == 0:
            source.env.choose((torch.arange(n, device=device) % 2 == 1).repeat_interleave(K))
        source.step(source.low(e.obs).argmax(1))
    arrays = {
        k: np.concatenate([v for label, v in tapes if label == k])
        for k in sorted({k for k, _ in tapes})
    }
    np.savez_compressed(folder / "states.npz", **arrays)
    save = dict(
        x=np.concatenate(high),
        obs=np.concatenate(obs),
        label=np.concatenate(labels),
        weight=np.concatenate(strength),
        outcomes=np.concatenate(outcomes),
        low_classes=np.concatenate(keydata),
    )
    np.savez_compressed(folder / "examples.npz", **save)
    csvout(folder / "branches.csv", catalog)
    m = save["obs"]
    hp = m[:, :, 13]
    pos = m[:, :, 14]
    stats = dict(
        eligible=n,
        points=cursor,
        draws=K,
        branches=cursor * K * 2,
        seed=SEED,
        both_actions_differ=int(
            (save["low_classes"][:, :, 0] != save["low_classes"][:, :, 1]).sum()
        ),
        varied_player_face=int((np.ptp(m[:, :, 1], 1) > 0).sum()),
        varied_enemy_face=int((np.ptp(m[:, :, [16, 28]], 1) > 0).any(1).sum()),
        varied_phase=int((np.ptp(m[:, :, [19, 31]], 1) > 0).any(1).sum()),
        elapsed=time.perf_counter() - tic,
        outcomes="kill clean loss loss16 remaining_frames misses dash_requests multi_hit",
        labels={
            k: sum(t["outcome"] == k for t in catalog) for k in ("swap", "keep", "tie", "ambiguous")
        },
    )
    write(folder / "stats.json", stats)
    print(stats, flush=True)


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        generate(OUT / "teacher")
