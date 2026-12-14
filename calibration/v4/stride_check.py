"""Compare the pre-registered movement change against new live data and both kernels."""

import argparse
import hashlib
import subprocess
import sys
from pathlib import Path

import numpy as np
from design import CFG, OUT, ROOT, write
from seal4 import read, sha, verify
from stride import RUST, WARP, copy_candidate

CANDIDATE = ROOT.parents[1] / "work" / "stride-candidate"


def collect(candidate, device):
    if candidate:
        sys.path.insert(0, str(CANDIDATE / "src"))
    from analyze import extract, score, sim_events, simulate, source

    from skulgym.duel.core import ROOT as actual

    assert actual.resolve() == (CANDIDATE if candidate else ROOT).resolve()
    cases = list(source("stride"))
    test = [t[1] for t in cases]
    data = simulate(test, device)
    if device == "cuda":
        assert np.array_equal(data, simulate(test, "cpu", "rust"))
    stats = []
    errors = []
    seen = 0
    for i, (_, case, raw) in enumerate(cases):
        timeline = data[i, : len(raw) - 1]
        expected = next((j for j, s in enumerate(raw) if s["motionClip"] == "AttackB"), None)
        # The 25th combat tick is the planned transition. A missing onset still has a window.
        start = expected if expected is not None else len(case["keys"]) - 103
        ref = np.asarray([x["x"] for x in raw[start : start + 11]])
        xp = timeline[start - 1 : start + 10, 2] / 1000 - 5
        diffs = np.abs(ref - xp)
        assert len(diffs) == 11
        errors.extend(diffs)
        seen += int(expected is not None)
        real, _, _ = extract(raw)
        sim = sim_events(timeline)
        grades = {
            label: score(real[label], sim[label]) for label in ("hit", "cast", "touch", "hurt")
        }
        stats.append(
            dict(
                case=case["name"],
                b=expected,
                sim_b=next((j for j, r in enumerate(timeline, 1) if r[6] == 2), None),
                x=ref.tolist(),
                pred=xp.tolist(),
                mae=float(diffs.mean()),
                events=grades,
            )
        )
    totals = {
        name: {k: sum(r["events"][name][k] for r in stats) for k in ("tp", "fn", "fp")}
        for name in stats[0]["events"]
    }
    result = dict(
        n=len(stats),
        observed_B=seen,
        sample_count=len(errors),
        mae=float(np.mean(errors)),
        p95=float(np.percentile(errors, 95)),
        peak=float(np.max(errors)),
        events=totals,
    )
    print("candidate" if candidate else "original", result)
    if candidate:
        # Descriptive same-policy replay only. These are previously opened initial
        # conditions. Never substitute this secondary run for the sealed trial.
        from contextlib import nullcontext
        from unittest.mock import patch

        import evaluate
        from evaluate import simulate as policy_sim
        from evaluate import totals
        from simulation import cpu_prepare

        specs = sorted(
            (r for r in read(OUT / "order.json") if r["policy"] == "ppo"),
            key=lambda t: (t["rep"], t["name"]),
        )
        with patch.object(evaluate, "prepare", cpu_prepare) if device == "cpu" else nullcontext():
            duels, _ = policy_sim(
                [s["start"] for s in specs],
                ["ppo"] * len(specs),
                dict(np.load(OUT / "model/actor.npz")),
                4,
                device=device,
                seed=8001,
                random=True,
            )
        result["secondary_closed_loop"] = totals(duels)
        result["secondary_records"] = [
            dict(id=k["id"], summary=d["summary"]) for k, d in zip(specs, duels, strict=True)
        ]
        print(
            "post hoc",
            [
                (n, s["clean"], s["clean_counter"], s["full"])
                for n, s in result["secondary_closed_loop"].items()
            ],
        )
    return dict(summary=result, rows=stats)


def run(device, out):
    verify()
    spec = read(OUT / "stride-lock.json")
    assert (
        spec["plan"] == sha(CFG / "stride.json")
        and spec["patch"] == hashlib.sha256((WARP + RUST).encode()).hexdigest()
    )
    assert spec["locked"][:19] < read(OUT / "stride/session.json")["start"][:19]
    out.mkdir(parents=True, exist_ok=True)
    copy_candidate(CANDIDATE, build=device == "cuda")
    for variant in ("original", "candidate"):
        subprocess.run(
            [
                sys.executable,
                str(Path(__file__).resolve()),
                "--device",
                device,
                "--out",
                str(out),
                "--variant",
                variant,
            ],
            check=True,
        )
        path = out / f"stride-{variant}.json"
        if out != OUT / "results" and (OUT / "results" / path.name).exists():
            assert read(OUT / "results" / path.name) == read(path)


if __name__ == "__main__":
    args = argparse.ArgumentParser()
    args.add_argument("--device", default="cpu", choices=("cpu", "cuda"))
    args.add_argument("--out", type=Path, default=OUT / "recomputed")
    args.add_argument("--variant", choices=("original", "candidate"))
    opts = args.parse_args()
    if opts.variant:
        write(
            opts.out / f"stride-{opts.variant}.json",
            collect(opts.variant == "candidate", opts.device),
        )
    else:
        run(opts.device, opts.out)
