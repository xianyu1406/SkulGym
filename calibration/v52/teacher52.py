"""Failure snapshots from development rollouts. Counterfactual sequences never run in the client."""

from eval52 import *
from collections import Counter
from skulgym import layout as L


def index_state(s, ix):
    return dict(
        arena=take(s["arena"], ix),
        history={k: v.index_select(0, ix) for k, v in s["history"].items()},
        rng=s["rng"],
    )


def concat(states):
    return dict(
        arena=combine([v["arena"] for v in states]),
        history={k: torch.cat([s["history"][k] for s in states]) for k in states[0]["history"]},
        rng=states[0]["rng"],
    )


@torch.no_grad()
def collect(bank, lo, device, leads=(4, 8, 16), horizon=720):
    n = len(bank[0])
    e = Mob(n=n, bank=bank, device=device, auto=False, horizon=horizon)
    e._reset(torch.arange(n, device=device))
    snapshots = []
    found = []
    anchors = []
    recent = []
    for step in range(horizon // 4):
        x, slot, second = e.observe(detail=True)
        base = lo(x[:, :80]).argmax(1)
        if step % 5 == 0:
            ix = (~e.done & (e.harm == 0)).nonzero().flatten()[:256]
            anchors.append(x.index_select(0, ix))
        recent.append(e.save_state())
        if len(recent) > 5:
            recent.pop(0)
        old = e.harm.clone()
        _, _, _, m = e.advance(base)
        ix = ((old == 0) & (m["loss"] > 0)).nonzero().flatten()
        if len(ix):
            raw = m["log"].index_select(0, ix)[:, :, 17:].reshape(len(ix), 4, e.cap, 12)[:, :, :, 8]
            tick = raw.sum(2).gt(0).int().argmax(1)
            src = raw.sum(1).argmax(1)
            for lead in leads:
                back = lead // 4
                if back >= len(recent) and back > 1:
                    continue
                back = min(back, len(recent) - 1)
                snapshots.append(index_state(recent[-back - 1], ix))
                for i, t, k, a, b in zip(
                    ix.tolist(), tick.tolist(), src.tolist(), slot[ix].tolist(), second[ix].tolist()
                ):
                    found.append(
                        dict(
                            index=i,
                            first=step * 4 + t + 1,
                            source=k,
                            priority=a,
                            other=b,
                            omitted=k not in (a, b),
                            start=(step - back) * 4,
                            lead=back * 4,
                        )
                    )
        if step % 20 == 19 and e.done.all():
            break
    return concat(snapshots) if snapshots else None, found, torch.cat(anchors)


@torch.no_grad()
def rescue(state, records, lo, device, windows=16):
    # 81 two-action interventions, one untouched branch, then the frozen prior.
    labels = []
    inputs = []
    first = []
    for start in range(0, len(records), 256):
        end = min(len(records), start + 256)
        n = end - start
        ix = torch.arange(start, end, device=device).repeat_interleave(82)
        b = torch.arange(82, device=device).repeat(n)
        e = Mob(n=len(ix), bank=state["arena"], device=device, auto=False)
        e.load_state(state, ix)
        cost = torch.zeros(len(ix), device=device)
        init = e.harm.clone()
        data = []
        for j in range(windows):
            x = e.observe()
            act = lo(x[:, :80]).argmax(1)
            if j < 2:
                forced = (b - 1) // 9 if not j else (b - 1) % 9
                cmd = torch.where(b > 0, forced, act)
                data.append((x[::82].clone(), act[::82].clone()))
            else:
                cmd = act
            _, _, _, m = e.advance(cmd)
            cost += (
                m["elapsed"]
                + 0.12 * m["requested"]
                + 6 * m["miss"]
                - 2 * m["damage"]
                + 3 * (act != cmd)
                - 80 * m["won"]
            )
        loss = (e.harm - init).reshape(n, 82)
        score = cost.reshape(n, 82) + loss * 1000.0
        choice = score.argmin(1)
        a = data[0][1]
        safe = (loss == 0).sum(1)
        best = loss.gather(1, choice[:, None])[:, 0]
        label = (choice - 1) // 9
        selected = (loss[:, 0] > best) & (best == 0) & (label != a)
        labels.append(label[selected])
        inputs.append(data[0][0][selected])
        first.append(data[0][0])
        facts = torch.stack([a, choice, safe, best, loss[:, 0], selected], 1).tolist()
        for q, (base, c, s, h, prev, use) in zip(records[start:end], facts):
            q.update(
                base=base,
                chosen=c,
                first_action=(c - 1) // 9 if c else base,
                safe=s,
                best_loss=h,
                original_loss=prev,
                supervise=bool(use),
            )
    return torch.cat(inputs), torch.cat(labels), torch.cat(first)


def run(out, device):
    lo = baseline(device)
    bank = combine(list(banks("train", device).values()))
    state, records, anchors = collect(bank, lo, device)
    print(len(bank[0]), len(records), len(set(r["index"] for r in records)), flush=True)
    x, y, initial = rescue(state, records, lo, device)
    print("interventions", len(records) * 82, "demos", len(x), "anchors", len(anchors), flush=True)
    csvout(out / "search.csv", records)
    np.savez_compressed(
        out / "teacher.npz",
        x=x.cpu().numpy(),
        y=y.cpu().numpy(),
        anchors=anchors.cpu().numpy(),
        initial=initial.cpu().numpy(),
    )
    np.savez_compressed(
        out / "snapshots.npz",
        **{f"arena{k}": v.cpu().numpy() for k, v in enumerate(state["arena"])},
        **{k: v.cpu().numpy() for k, v in state["history"].items()},
        rng=state["rng"].cpu().numpy(),
    )


if __name__ == "__main__":
    with torch.cuda.stream(torch.cuda.Stream()):
        run(OUT, "cuda")
