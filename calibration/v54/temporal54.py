"""V5.3 mobility plus a reproducible, pre-specified short recovery sensitivity diagnostic.
Changing the recovery wait alone has no effect on the original frozen trials.
"""

from common54 import *
from match53 import truth, pair_events, events, same_input
from roll53 import start, opening, cover
from skulgym.volley.agent import VolleyGym
from skulgym.volley.policy import correct
from world53 import branch, features
from skulgym.mob.network import decide
import torch
from itertools import islice


def fork(bank):
    s, w, slot, orbs, k, c, p, t = (v.clone() for v in bank)
    # Remove the long random post-hit delay. Keep attack cadence and reach.
    p[:, :, 7] = 0
    p[:, :, 5] = 1
    return s, w, slot, orbs, k, c, p, t


@torch.no_grad()
def closed(plan, b, device):
    lo, core, net = branch(device)
    env = VolleyGym(b, device)

    def mask(names):
        return torch.tensor([t["arm"] in names for t in plan], device=device)

    high = mask(("neural", "neural_hold"))
    rule = mask(("rule", "rule_hold"))
    hold = mask(("rule_hold", "neural_hold"))
    last = torch.zeros_like(hold)
    logs = []
    for j in range(180):
        act, _, _, x = decide(env, lo, "all", core)
        z = env.observe("urgent")
        a = torch.where(high, act, lo(z[:, :80]).argmax(1))
        p, ctx = features(env, torch.where(high[:, None], x, z), a)
        trigger = p[:, :, 17].masked_fill(p[:, :, 17] <= 0, 2.0).amin(1) * 16
        u = torch.where(
            rule,
            correct("rule", net, p, ctx, a),
            torch.where(high, correct("neural", net, p, ctx, a), a),
        )
        last = hold & ~last & (trigger <= 5) & (ctx[:, 2] > 0) & (u >= 3) & (u <= 5)
        out = env.advance(u.masked_fill(last, 0))[-1]
        logs.append(out["log"].clone())
        if j % 20 == 19 and env.done.all():
            break
    env.engine.check()
    return np.concatenate(
        [opening(tuple(v.cpu().numpy() for v in b[:3]))[:, None], torch.cat(logs, 1).cpu().numpy()],
        1,
    )


def run(out, device="cpu", limit=100):
    if device == "cpu":
        torch.set_num_threads(2)
    plan = refphase("A")
    source = stream(out / "A-timeline.jsonl.gz")
    details = []
    summary = []
    frames = []
    while tapes := list(islice(source, limit)):
        batch = [
            plan[u["id"]]
            | dict(
                variant=int(u["spawn"][0] < 3.73)
                if u["seed"] == 17
                else int(u["spawn"][1] > 12.125)
            )
            for u in tapes
        ]
        base = start(batch, "spawn", device)
        short = fork(base)
        cold = start(batch, "calibrated", device)
        banks = [base, short, cold]
        # Pairwise, same keys and then autonomously recomputed controls.
        bank = tuple(torch.cat(v) for v in zip(*banks))
        open_, _ = same_input(bank, tapes * 3, device)
        loop = closed(batch * 3, bank, device)
        for idx, condition in enumerate(["spawn", "short", "cold"]):
            for target, sample in enumerate(tapes):
                r = truth(sample)
                for mode, src in [("same", open_), ("closed", loop)]:
                    sim = src[idx * len(batch) + target]
                    nf = min(len(r), 1 + int(sim[1:, 0].sum()))
                    if nf <= 1 or sim[0, 4] != 100 or not np.all(sim[0, 18:43:12]):
                        continue
                    ref = r[:nf]
                    pred = sim[:nf]
                    meta = dict(
                        seed=sample["seed"], id=sample["id"], condition=condition, mode=mode
                    )
                    real = cover(ref[:-1])
                    estimated = cover(pred[:-1])
                    frames.append(
                        meta
                        | dict(
                            ticks=nf - 1,
                            live=int(real.sum()),
                            sim=int(estimated.sum()),
                            hit=int((real & estimated).sum()),
                            first_key=next(
                                (t for t in range(1, nf) if ref[t, 1] != pred[t, 1]), None
                            ),
                        )
                    )
                    for i in range(3):
                        for tag in (
                            "wind",
                            "lock",
                            "turn",
                            "strike",
                            "interrupted",
                            "reengage",
                            "contact",
                        ):
                            obs = events(ref, i, tag)
                            est = events(pred, i, tag)
                            offsets, lost, extra = pair_events(obs, est)
                            details.append(
                                meta
                                | dict(
                                    slot=i,
                                    event=tag,
                                    tp=len(offsets),
                                    miss=lost,
                                    fp=extra,
                                    offsets=offsets,
                                    live_first=obs[0][0] if obs else None,
                                    sim_first=est[0][0] if est else None,
                                )
                            )
    for meta, items in group(details, "seed", "condition", "mode", "event"):
        tp = sum(q["tp"] for q in items)
        miss = sum(q["miss"] for q in items)
        fp = sum(q["fp"] for q in items)
        diff = [abs(x) for q in items for x in q["offsets"]]
        summary.append(
            meta
            | dict(
                tp=tp,
                miss=miss,
                fp=fp,
                f1=round(2 * tp / (2 * tp + miss + fp), 5) if tp + miss + fp else None,
                p50=float(np.median(diff)) if diff else None,
                p95=float(np.percentile(diff, 95)) if diff else None,
            )
        )
    csvout(out / "timing-actors.csv", details)
    csvout(out / "timing-summary.csv", summary)
    csvout(out / "timing-coverage.csv", frames)
    print("paired motion", len(frames), flush=True)


if __name__ == "__main__":
    run(OUT / "results")
