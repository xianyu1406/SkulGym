"""Offline V3 verification entry point. Never imports the live client."""

import argparse
from pathlib import Path

import chart
import eval_combat
import fit
import movement
import results
import tables
from audit import audit, dataset
from data import CFG, OUT, ROOT, digest, read
from freeze import verify

import skulgym


def run(out, device, archived=False):
    if Path.cwd() != ROOT or not Path(skulgym.__file__).resolve().is_relative_to(ROOT / "src"):
        raise RuntimeError("incorrect working directory or package")
    checkpoint = verify()
    assert checkpoint["frozen"] < read(OUT / "blind/session.json")["start"]
    out.mkdir(exist_ok=True, parents=True)
    if not archived:
        if out in (OUT.resolve(), (OUT / "final").resolve(), CFG.resolve()):
            raise ValueError("preserve original measurements")
        # Redirect the frozen estimator's output only, leave all raw inputs read-only.
        fit.CFG = out / "configs"
        fit.OUT = out
        fit.measure()
        for name in ("entry", "ent", "archer", "training", "targets"):
            assert digest(fit.CFG / (name + ".json")) == digest(CFG / (name + ".json"))
        movement.replay(out, device)
    ts = dataset()
    if archived:
        rows = read(out / "events.json")
    else:
        rows, _ = eval_combat.run(ts, out, device)
    counts = audit(ts, rows, out)
    results.extra(out, device)
    results.report(out)
    chart.render(out)
    tables.build(out)
    if not archived:
        for key in ("scores.json", "events.json"):
            if read(out / key) != read(OUT / "final" / key):
                raise RuntimeError("offline reconstruction differed: " + key)
    print("structural checks complete", dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--device", default="cpu", choices=["cuda", "cpu"])
    parser.add_argument("--out", type=Path, default=OUT / "recomputed")
    parser.add_argument("--archived", action="store_true")
    args = parser.parse_args()
    run(args.out.resolve(), args.device, args.archived)
