"""Secondary paired simulation on the already opened scenarios. No model selection."""

import numpy as np
import torch
from common41 import CFG, OUT, read, csvout
from batch41 import prepare, paired
from sim41 import roll
from seal41 import verify


def analyze_ablation(folder, device):
    lock = verify()
    cases = read(CFG / "blind.json")
    packs = [
        paired(prepare(cases, device, seed=z)) for z in read(CFG / "protocol.json")["sim_seeds"]
    ]
    bank = tuple(torch.cat(d) for d in zip(*packs, strict=True))
    out = []
    for cfg in read(OUT / "selection.json")["all"]:
        run = OUT / "train" / cfg["run"]
        with np.load(run / "actor.npz") as npz:
            agent = {"agent": dict(npz)}
        samples = list(
            roll(
                bank,
                "agent",
                agent,
                read(run / "settings.json")["extra"],
                device=device,
                detailed=False,
            )
        )
        for group in ("all", "near", "far", "cd", "long_cd", "ready", "double"):
            arr = []
            for i, t in enumerate(samples):
                case = cases[(i // 2) % len(cases)]
                cd = round(t["initial"]["cd"] * 42)
                groups = ["all", ("near", "far")[i % 2], case["group"]]
                if cd:
                    groups.append("cd")
                if cd >= 17:
                    groups.append("long_cd")
                if group in groups:
                    arr.append(t["summary"])
            result = dict(
                variant=cfg["variant"],
                seed=cfg["seed"],
                selected=lock["selected"] == cfg["run"],
                group=group,
                n=len(arr),
                **{
                    k: sum(r[k] for r in arr)
                    for k in (
                        "kill",
                        "clean",
                        "loss",
                        "miss",
                        "casts",
                        "b1",
                        "active_at_start",
                        "full",
                        "chain_any",
                        "dash_requests",
                        "dash_starts",
                        "attack_requests",
                        "attack_starts",
                        "ineffective",
                    )
                },
            )
            f = [r["kill_frame"] for r in arr if r["kill"]]
            result.update(
                median=float(np.median(f)) if f else None,
                p95=round(float(np.percentile(f, 95)), 3) if f else None,
            )
            out.append(result)
    csvout(folder / "ablation.csv", out)
    return out
