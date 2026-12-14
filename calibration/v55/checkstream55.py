"""Use the frozen actor source from the trial itself. All predictions must be recomputed."""

import sys
from pathlib import Path
from collections import Counter
import gzip
import json
import hashlib

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "reports-v5.5"


def validate_phase(phase):
    freeze = DATA / "versions" / phase
    sys.path.insert(0, str(ROOT / "calibration/v54"))
    sys.path.insert(0, str(freeze))
    from common55 import OUT, stream, read, sha, check, natural, initial

    m = read(DATA / phase / "session.json")
    check(m)
    assert OUT == DATA
    lock = DATA / (phase + "-lock.json")
    assert sha(lock) == m["lock"]
    for name, fingerprint in read(lock)["files"].items():
        p = ROOT / name
        if p.parent == ROOT / "calibration/v55":
            p = freeze / p.name
        assert sha(p) == fingerprint, p
    if not phase.startswith("census"):
        from episode55 import Run

        assert Path(sys.modules["episode55"].__file__).parent == freeze
        if read(lock)["protocol"].get("surface", False):
            from surface55 import SpatialRun as Run

            assert m["plugin"] == sha(ROOT / "calibration/v55surface/bin/SkulGym.dll")
        else:
            assert m["plugin"] == sha(ROOT / "calibration/v4live/bin/SkulGym.dll")
    total = Counter()
    for i, (spec, t) in enumerate(
        zip(read(DATA / (phase + "-order.json")), m["trials"], strict=True)
    ):
        assert t["id"] == i and all(t[k] == v for k, v in spec.items())
        archive = DATA / phase / t["file"]
        assert sha(archive) == t["sha256"]
        run = None
        key = None
        outcome = None
        stopped = False
        for r in stream(archive):
            kind = r["kind"]
            if kind == "intro":
                assert not natural(r["state"])
                continue
            if kind == "spawn":
                s = r["state"]
                initial(s)
                assert s["seed"] == t["seed"] and s["map"] == t["map"]
                if phase.startswith("census"):
                    assert t["status"] == "seen"
                    continue
                if t["status"] == "map_mismatch":
                    assert spec["expected"] != s["map"]
                    continue
                run = Run(t["arm"], s, t["need"], t["limit"])
                continue
            assert run and not stopped
            if kind == "decision":
                assert key is None
                d, key = run.select()
                assert d is not None and json.dumps(d, sort_keys=True) == json.dumps(
                    {k: v for k, v in r.items() if k != "kind"}, sort_keys=True
                ), (phase, i, run.t, "choice")
                total["decisions"] += 1
                continue
            if key is None:
                d, key = run.select()
                assert d is None
            assert r["key"] == key
            if kind == "error":
                try:
                    run.tick(key, r["state"])
                except Exception as e:
                    assert repr(e) == t["error"]
                    stopped = True
                    continue
                raise AssertionError("unreproduced technical error")
            assert kind == "frame"
            event, outcome = run.tick(key, r["state"])
            assert all(r[k] == value for k, value in event.items()), (phase, i, run.t, "event")
            stopped = bool(outcome)
            total["steps"] += 1
            key = None
        if run:
            if t["status"] == "technical":
                if not stopped:
                    try:
                        run.select()
                    except Exception as e:
                        assert repr(e) == t["error"]
                    else:
                        raise AssertionError("unreproduced error")
                total["retained_errors"] += 1
            else:
                assert outcome == t["status"], (phase, i, outcome, t["status"])
            for k, v in run.summary().items():
                assert t[k] == v, (phase, i, k)
        total["episodes"] += 1
    print(phase, dict(total), "all receipts reproduced", flush=True)


if __name__ == "__main__":
    assert __debug__
    validate_phase(sys.argv[1])
