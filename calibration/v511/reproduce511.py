"""Reconstruct the V5.1.1 stage without opening Steam or running a new training loop."""

import argparse, gzip, shutil
import torch
from common511 import OUT, ROOT, read, write, csvout, sha
from verify511 import sources, verify_checkpoints, replay_review, deep
from sim511 import run as simulate
from audit511 import audit, prep_and_decisions, rows
from alignment511 import drift, old_checks
from tables511 import tabulate, markdown
from analysis511 import classify_incidents, pairing, switches, origin
from sync511 import run as alignment
from effects511 import run as effects
from failures511 import run as failures
from witness511 import localize
from view511 import replay, plot_timing, plot_validation


def same(x, y):
    if x.suffix == ".gz":
        with gzip.open(x) as a, gzip.open(y) as b:
            equal = a.read() == b.read()
    elif x.name.endswith("-audit.json"):
        lhs, rhs = read(x), read(y)
        # CPU/GPU logits may differ in their last bits. Check every
        # hard choice as well as the pre-existing absolute error bound.
        for audit_record in (lhs, rhs):
            for row in audit_record["parity"].values():
                assert row["disagree"] == 0 and 0 <= row.pop("max_error", 0) < 1e-4
        equal = lhs == rhs
    elif x.suffix == ".json":
        equal = read(x) == read(y)
    else:
        equal = sha(x) == sha(y)
    if not equal:
        raise ValueError("reconstruction mismatch " + x.name)


def assemble(out, device):
    packages = {}
    differences = []
    index = []
    for phase in ("timing", "exam"):
        trials, raw = audit(out, phase, device)
        sims = rows(out / f"{phase}-sim.jsonl.gz")
        packages[phase] = (trials, raw, sims)
        subset = drift(out, phase, trials, raw, sims, device)
        csvout(out / f"{phase}-differences.csv", subset)
        differences += subset
        index.extend(
            dict(
                phase=phase,
                id=t["id"],
                file=t["file"],
                name=t["name"],
                rep=t["rep"],
                arm=t["arm"],
                lead=t["lead"],
                sha256=t["sha256"],
                status=t["summary"]["status"],
                error=t.get("error", ""),
            )
            for t in trials
        )
    csvout(out / "raw-index.csv", index)
    csvout(out / "differences.csv", differences)
    prep_and_decisions(out, packages)
    data, catalog = tabulate(out, packages)
    pairing(out, data)
    switches(out)
    classify_incidents(out, data, differences)
    alignment(out, packages, device)
    localize(out, packages, device)
    markdown(out, catalog)
    plot_timing(out, catalog)
    plot_validation(out)
    replay(out, packages)


def rebuild(device, record=False, full=False):
    if not __debug__:
        raise RuntimeError("Do not disable Python assertions")
    if device == "cpu":
        torch.set_num_threads(2)
    if full and device != "cuda":
        raise RuntimeError("Full teacher search uses CUDA")
    if full and record:
        raise ValueError("Search is read-only for delivered data")
    out = OUT / ("results" if record else "recomputed")
    out.mkdir(exist_ok=True)
    sources(out)
    verify_checkpoints(out, device)
    replay_review(out, device)
    if not record:
        for phase in ("timing", "exam"):
            simulate(phase, out, device, device == "cuda")
        effects(out, device)
        failures(out, device)
        if full:
            deep(out, device)
        else:
            # Training-pool exhaustive labels are independently regenerated only
            # by --search. Do not treat imported screening files as a fresh run.
            for name in ("failure-classes.csv", "class-stats.json"):
                shutil.copy2(OUT / "results" / name, out / name)
    old_checks(out, device)
    origin(out)
    assemble(out, device)
    if not record:
        for p in sorted((OUT / "results").iterdir()):
            if p.suffix == ".png":
                continue
            if not full and p.name in ("failure-classes.csv", "class-stats.json"):
                continue
            same(p, out / p.name)
    print("Reproduced", out, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--search", action="store_true")
    p.add_argument("--assemble", action="store_true")
    opt = p.parse_args()
    if opt.device == "cuda":
        with torch.cuda.stream(torch.cuda.Stream()):
            rebuild(opt.device, opt.assemble, opt.search)
    else:
        rebuild(opt.device, opt.assemble, opt.search)
