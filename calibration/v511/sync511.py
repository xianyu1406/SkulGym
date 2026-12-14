"""Offline re-initialization ablation. The input after the boundary is always the same recorded command.
Never use this path for scoring or policy observations.
"""

from common511 import OUT, V51, read, rows, csvout, write
from batch5 import Engine, L, gather, join
from evaluation51 import starts
from sim511 import banks
import torch
import numpy as np
from collections import Counter


def inject(bank, openings, mode):
    s, w, priority = [x.clone() for x in bank]
    if mode == "original":
        return s, w, priority
    h = torch.tensor(
        [[[e["x"] - q["x"], e["dir"], e["phase"]] for e in q["actors"]] for q in openings],
        device=s.device,
    )
    for k in (0, 1):
        offset = k * 10
        if mode in ("dx", "visible"):
            s[:, L.BX if k == 0 else L.X2] = s[:, L.X] + (h[:, k, 0] * 1000).round().int()
        if mode in ("face", "visible"):
            w[:, offset + 4] = h[:, k, 1].int()
        if mode in ("age", "visible"):
            phase = h[:, k, 2].int()
            w[:, offset + 2] = phase
            # Public Attack and Hit clips exclude one another. Only replace the
            # simulated busy latch when the visible actor is already attacking.
            live = phase > 0
            w[:, offset].masked_fill_(live, 1)
            w[:, offset + 1].masked_fill_(live, 0)
            w[:, offset + 3].masked_fill_(live, 0)
    return s, w, priority


def ablation(name, bank, tapes, metadata, device):
    n = len(tapes)
    modes = ("original", "dx", "face", "age", "visible")
    init = [t["initial"] for t in tapes]
    cmds = torch.tensor(
        [
            [r["cmd"] for r in t["frames"][:16]] + [0] * (16 - min(16, len(t["frames"])))
            for t in tapes
        ],
        device=device,
        dtype=torch.long,
    ).T
    e = Engine(n * len(modes), device, repeat=1)
    e.load(join([inject(bank, init, mode) for mode in modes]))
    log = (
        torch.cat([e.tick(a.repeat(len(modes))).clone() for a in cmds], 1)
        .cpu()
        .numpy()
        .reshape(len(modes), n, 16, 39)
    )
    out = []
    for j, rows_ in enumerate(tapes):
        span = rows_["frames"][:16]
        sample = metadata[j]
        truth = [
            (t, rows_["initial"]["actors"][0]["id"] != c[0])
            for t, f in enumerate(span, 1)
            for c in f["contacts"]
            if c[2] > 0
        ]
        for mi, mode in enumerate(modes):
            trace = log[mi, j, : len(span)]
            model = [(t, k) for t, x in enumerate(trace, 1) for k in (0, 1) if x[19 + 11 * k] > 0]
            remain = model.copy()
            delta = []
            for t, k in truth:
                near = sorted(
                    (abs(t - u), idx)
                    for idx, (u, l) in enumerate(remain)
                    if k == l and abs(t - u) <= 2
                )
                if near:
                    dt, idx = near[0]
                    delta.append(dt)
                    remain.pop(idx)
            a = next((t for t, f in enumerate(span, 1) if f["loss"]), None)
            b = next((t for t, x in enumerate(trace, 1) if x[19] + x[30]), None)
            x0 = init[j]
            out.append(
                dict(
                    stage=name,
                    id=sample["id"],
                    arm=sample.get("arm", sample["policy"]),
                    case=sample["name"],
                    cohort=sample["cohort"],
                    lead=sample["lead"],
                    mode=mode,
                    span=len(span),
                    hp_start=x0["hp"],
                    true_loss=sum(f["loss"] for f in span),
                    estimated_loss=int(trace[:, [19, 30]].sum()),
                    first_hurt=a,
                    estimated_hurt=b,
                    same_any=(a is None) == (b is None),
                    tp=len(delta),
                    fn=len(truth) - len(delta),
                    fp=len(remain),
                    abs_dt=sum(delta),
                    same_first=a == b,
                )
            )
    return out


def run(folder, packages, device):
    data = []
    summary = []
    for name in ("old-pressure", "old-main", "timing", "exam"):
        if name.startswith("old-"):
            phase = "pressure" if name == "old-pressure" else "live"
            bank, _ = starts(device, phase == "pressure")
            alltrials = read(V51 / phase / "session.json")["trials"]
            records = [
                q
                for q in alltrials
                if q["id"]
                in ((27, 53, 96, 159, 173, 202, 221, 250) if phase == "pressure" else (12, 172))
            ]
            samples = []
            for t in records:
                src = rows(V51 / phase / t["file"])
                samples.append(
                    dict(
                        initial=next(q for q in src if q["kind"] == "initial"),
                        frames=[q for q in src if q["kind"] == "frame"],
                    )
                )
        else:
            bank, _ = banks(name, device)
            tr, raw, sim = packages[name]
            records = [
                r
                for r in tr
                if not r["summary"]["technical"]
                and raw.get(r["id"], {}).get("frames")
                and not sim[r["id"]]["summary"]["technical"]
            ]
            samples = [raw[t["id"]] for t in records]
        b = gather(bank, torch.tensor([q["id"] for q in records], device=device))
        data.extend(ablation(name, b, samples, records, device))
    for a, b, c in sorted({(r["stage"], r["cohort"], r["mode"]) for r in data}):
        q = [r for r in data if (r["stage"], r["cohort"], r["mode"]) == (a, b, c)]
        summary.append(
            dict(
                stage=a,
                cohort=b,
                mode=c,
                n=len(q),
                **{
                    k: sum(r[k] for r in q)
                    for k in (
                        "true_loss",
                        "estimated_loss",
                        "same_any",
                        "same_first",
                        "tp",
                        "fn",
                        "fp",
                        "abs_dt",
                    )
                },
            )
        )
    csvout(folder / "init-diagnostic.csv", data)
    csvout(folder / "init-ablation.csv", summary)
    return summary
