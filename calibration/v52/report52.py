"""Rebuild each scored trajectory from observed events, and keep blind and diagnostic trials separate."""

from common52 import *
from tables52 import *
from simulate52 import report_phase
from audit52 import audit, measure, networks
from view52 import bundle, viewer
from diagnose52 import windows
from scene52 import calibrate
from split52 import order
from seal52 import scheduled
import argparse, torch


def dump_json(path, rows):
    with gzip.open(path, "wt", encoding="utf8", newline="\n", compresslevel=3) as f:
        for r in rows:
            f.write(
                json.dumps(
                    r,
                    ensure_ascii=False,
                    allow_nan=False,
                    separators=(",", ":"),
                    default=lambda x: x.item(),
                )
                + "\n"
            )


def session(phase, preview=0):
    root = OUT / phase
    meta = read(root / "session.json")
    if not preview:
        check(meta)
    if phase in ("exam", "timing"):
        lock = read(OUT / (phase + "-lock.json"))
        verify(lock["files"])
        assert sha(OUT / (phase + "-lock.json")) == meta["lock"]
        spec = read(OUT / (phase + "-order.json"))
        expected = (
            order(read(CFG / "exam.json"), read(OUT / "protocol.json")["arms"])
            if phase == "exam"
            else scheduled()
        )
        assert spec == expected
        if not preview:
            assert len(meta["trials"]) == lock["n"] == len(spec)
    else:
        spec = (
            read(OUT / (phase + "-order.json"))
            if (OUT / (phase + "-order.json")).exists()
            else None
        )
    take = meta["trials"][:preview] if preview else meta["trials"]
    for i, t in enumerate(take):
        assert t["id"] == i and t["status"] and sha(root / t["file"]) == t["sha256"]
        if spec is not None:
            assert all(t[k] == v for k, v in spec[i].items())
    return take


def probes(dest):
    index = []
    for phase in ("probe", "survey", "scan", "dev", "screen"):
        for t in session(phase):
            index.append(
                dict(
                    phase=phase,
                    **{
                        k: t.get(k)
                        for k in (
                            "id",
                            "file",
                            "sha256",
                            "map",
                            "seed",
                            "name",
                            "arm",
                            "status",
                            "loss",
                        )
                    },
                )
            )
    csvout(dest / "dev-index.csv", index)
    q = session("dev")
    nets = networks()
    vals = [measure("dev", t, audit("dev", t, nets)) for t in q]
    csvout(dest / "development.csv", vals)
    calibrate(dest)
    assert (dest / "walk-fit.csv").read_bytes() == (OUT / "walk-fit.csv").read_bytes()


def run(dest, device, preview=0):
    dest.mkdir(exist_ok=True, parents=True)
    if device == "cpu":
        torch.set_num_threads(2)
    index = []
    rows = []
    matches = []
    diag = []
    comparisons = []
    charts = []
    losses = []
    actions = []
    full = []
    old_scores = []
    nets = networks(OUT / "model/selected.npz")
    for phase in ["exam"] if preview else ["exam", "timing"]:
        plan = session(phase, preview)
        raw = []
        for t in plan:
            index.append(
                dict(
                    phase=phase,
                    **{
                        k: t.get(k)
                        for k in (
                            "id",
                            "file",
                            "sha256",
                            "map",
                            "seed",
                            "name",
                            "arm",
                            "rep",
                            "lead",
                            "group",
                            "status",
                            "error",
                        )
                    },
                )
            )
            tape = audit(phase, t, nets)
            raw.append(tape)
            if tape:
                for d in tape["decisions"]:
                    actions.append(dict(phase=phase, id=t["id"], arm=t["arm"], **d))
        print(
            phase,
            "reconstructed",
            len(plan),
            "episodes",
            sum(len(t["frames"]) for t in raw if t),
            "ticks",
            flush=True,
        )
        sims, scores, gaps, diagnostics, frames, legacy = report_phase(phase, plan, raw, device)
        old_scores.extend(legacy)
        matches.extend(gaps)
        diag.extend(diagnostics)
        comparisons.extend(frames)
        rows.extend(scores)
        for t, tape in zip(plan, raw):
            r = measure(phase, t, tape)
            sim = sims[t["id"]]
            rows.append(r)
            charts.append(bundle(phase, t, tape, sim, r))
            full.append(dict(phase=phase, id=t["id"], **sim))
        losses.extend(windows(phase, plan, raw, device))
        print("diagnostics", len(losses), Counter(r["classification"] for r in losses), flush=True)
    csvout(dest / "legacy-orientation.csv", old_scores)
    csvout(dest / "raw-index.csv", index)
    csvout(dest / "first-difference.csv", matches)
    csvout(dest / "recovery.csv", losses)
    dump_json(dest / "actions.jsonl.gz", actions)
    dump_json(dest / "simulation.jsonl.gz", full)
    header = "phase id tick live_key closed_key live_focus closed_focus live_x closed_x fixed_x live_loss closed_loss fixed_loss aligned_loss live_hp closed_hp live_cd closed_cd".split()
    header += [
        a + "_" + b
        for a in "ABC"
        for b in "x phase face hp fixed_x fixed_phase fixed_face fixed_hp".split()
    ]
    assert len(header) == len(comparisons[0])
    with gzip.open(dest / "frame-diff.csv.gz", "wt", encoding="utf-8-sig", newline="") as fp:
        w = csv.writer(fp)
        w.writerow(header)
        w.writerows(comparisons)
    tabulate(dest, rows, diag)
    viewer(dest, charts)
    if not preview:
        probes(dest)
    print("verified", len(index), len(actions), len(comparisons), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--device", default="cpu")
    p.add_argument("--preview", type=int, default=0)
    p.add_argument("--dest", type=Path, default=OUT / "results")
    a = p.parse_args()
    run(a.dest, a.device, a.preview)
