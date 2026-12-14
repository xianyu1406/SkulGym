"""One physical bank per panel. Every arm starts from the identical state."""

from common52 import *
import torch, numpy as np
from skulgym.mob.env import Mob
from skulgym.mob.network import SetActor, baseline, historical, decide
from pool52 import banks, combine
from scene52 import scene
from skulgym.mob import prepare, take


@torch.no_grad()
def evaluate(env, actor, arm, net=None, legacy=(None, None), retain=False):
    n = env.n
    dev = env.device
    env._reset(torch.arange(n, device=dev))
    steps = []
    tape = []
    for j in range((env.horizon + 3) // 4):
        prior = env.engine.slots.clone()
        a, slot, other, x = decide(env, actor, arm, net, legacy)
        active = ~env.done
        reward, term, trunc, m = env.advance(a)
        tr = m["log"][:, :, 17:].reshape(n, 4, env.cap, 12)
        missed = (
            tr[:, :, :, 8]
            * ((env.columns != slot[:, None]) & (env.columns != other[:, None]))[:, None, :]
        ).sum((1, 2))
        steps.append(
            torch.stack(
                [
                    m["won"],
                    m["clean"],
                    m["loss"],
                    m["elapsed"],
                    m["miss"],
                    m["requested"],
                    m["dash"],
                    m["kills"],
                    missed,
                    (prior != slot) & active,
                    trunc,
                    m["damage"],
                ],
                1,
            )
        )
        if retain:
            tape.append((a.clone(), slot, other, m["log"].clone()))
        if j % 16 == 15 and env.done.all():
            break
    fields = "win clean loss frames miss request dash kills omitted active timeout damage".split()
    data = [dict(zip(fields, row, strict=True)) for row in torch.stack(steps).sum(0).cpu().tolist()]
    return data, tape


def summary(data):
    q = {k: sum(x[k] for x in data) for k in data[0]}
    t = [x["frames"] for x in data if x["win"]]
    return dict(
        n=len(data),
        **q,
        worst=max(x["loss"] for x in data),
        p95=round(float(np.percentile(t, 95)), 2) if t else None,
    )


def rank(s):
    return (
        s["win"],
        s["clean"],
        -s["loss"],
        -s["worst"],
        -(s["p95"] or 10000),
        -s["frames"] - s["miss"] * 8 - s["request"] * 2,
    )


def benchmark(part, device, folder, final=False):
    actor = baseline(device)
    old = historical(device)
    net = None
    arms = ["near", "urgent", "nearest_live", "active", "defence"]
    if final:
        net = SetActor().to(device)
        net.load_state_dict(
            torch.load(OUT / "model/selected.pt", map_location=device, weights_only=True)
        )
        arms += ["all", "masked"]
    cols = banks(part, device)
    b = combine(list(cols.values()))
    e = Mob(n=len(b[0]), device=device, bank=b, auto=False)
    report = []
    full = []
    for arm in arms:
        data, _ = evaluate(e, actor, arm, net, old)
        offset = 0
        for k, b0 in cols.items():
            m = len(b0[0])
            stats = summary(data[offset : offset + m])
            report.append(dict(count=k, arm=arm, **stats))
            full.extend(
                dict(count=k, arm=arm, index=j, **q)
                for j, q in enumerate(data[offset : offset + m])
            )
            print(
                k,
                arm,
                stats["n"],
                stats["win"],
                stats["clean"],
                stats["loss"],
                stats["omitted"],
                flush=True,
            )
            offset += m
    csvout(folder / (part + "-rollouts.csv"), full)
    csvout(folder / (part + "-scores.csv"), report)


if __name__ == "__main__":
    from pool52 import build

    if not (CFG / "train.json").exists():
        build()
    benchmark("val", "cuda", OUT)
