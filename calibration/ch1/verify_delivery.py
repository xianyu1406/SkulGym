"""Single-command audit of both frozen ten-start cohorts and the room gate.
Uses the standard library only; accepts the independent ZIP or extracted tree.
"""

import argparse, sys, hashlib, json, zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive, inspect_batch, digest
from independent_chapter import inspect
from outledger import compare
from witness import corroborate
from invoice import inspect as purchases


def verify_file(arc):
    if not arc.z:
        return
    index = arc.z.read("INVENTORY.sha256").decode().splitlines()
    expected = {}
    for line in index:
        h, k = line.split("  ", 1)
        assert k not in expected
        expected[k] = h
    assert len(index) + 2 == len(arc.z.namelist())
    for k, h in expected.items():
        with arc.z.open(k) as f:
            assert hashlib.file_digest(f, "sha256").hexdigest() == h, k
    print("Content-addressed members verified:", len(index), flush=True)


def check(root, all_gates=False):
    arc = Archive(root)
    verify_file(arc)
    base = "reports-ch1/"
    done = arc.read(base + "delivery.json")
    assert (
        done["sets"][-1] == done["last"] and arc.hash(base + "acceptance.csv") == done["criteria"]
    )
    last = arc.read(base + "registration/" + done["last"] + ".json")
    gate = last["prior_gate"]
    for g in ["gate01", "gate02", gate] if all_gates else [gate]:
        result = inspect_batch(arc, g)
        print(g, result["trials"], "assignments, passed", result["gate"]["passed"], flush=True)
        if g == gate:
            assert result["gate"]["passed"]
    successes = {(x["name"], x["id"]): x for x in arc.read(base + "champions/witness-all.json")}
    prior = set()
    experiments = []
    for n in done["sets"]:
        q = arc.read(base + "registration/" + n + ".json")
        assert len(q["plan"]) == 10 and q["kind"] == "chapter-eval"
        if q.get("postcheck"):
            for method, file in (("attribution", "outledger.py"), ("witness", "witness.py")):
                assert arc.hash("calibration/ch1/" + file) == q["postcheck"][method]
                assert (
                    arc.hash(base + "versions/" + n + "/calibration/ch1/" + file)
                    == q["postcheck"][method]
                )
        seeds = set(t["seed"] for t in q["plan"])
        assert len(seeds) == 10 and not prior & seeds
        prior.update(seeds)
        first = q["first_run"]
        lock = arc.read(base + "registration/" + first + ".json")
        stable = arc.read(base + "champions/" + first + "/handover.json")
        assert stable["registry"] == arc.hash(base + "registration/" + first + ".json")
        assert stable["policy"] == q["policy_sources"] and stable["networks"] == q["networks"]
        assert q["config"]["budgets"] == stable["budgets"] and stable["sealed"] <= q["time"]
        assert q["validation"]["sample"] == stable["witness"]["sha"]
        for z in (first, n):
            info, rows = inspect(arc, z)
            assert info == arc.read(base + "results/" + z + "/chapter-proof.json")
            before = arc.read(base + "results/" + z + "/steps.json")
            corrected = arc.read(base + "outgoing/" + z + "/corrections.json")
            config = arc.read(base + "registration/" + z + ".json")["config"]
            folder = base + "runs/" + z + "/"
            alltrials = arc.read(folder + "session.json")["trials"]
            assert len(rows) == len(before) == len(corrected) == len(alltrials)
            paths = set()
            verified = []
            for r, old, changes, t in zip(rows, before, corrected, alltrials, strict=True):
                assert r["full"] == old["full"] and r["status"] == old["status"]
                if not r["full"]:
                    continue
                i = r["id"]
                raw = arc.raw(folder + t["file"])
                check = compare(raw, t, json.loads(json.dumps(r)), config)
                assert json.loads(json.dumps(check)) == changes
                w = corroborate(arc, z, r)
                assert all(x["matched"] for x in purchases(raw, i, t))
                origin = successes[z, i]
                assert w["sha"] == origin["sha"] and w["frames"] == origin["frames"]
                assert (
                    w["control"] == origin["control"]
                    and w["counter_events"] == origin["counter_events"]
                )
                assert r["response"] == w["control"]["t"] == r["frames"]
                assert len(w["death_ids"]) == 1
                assert set(w["death_ids"]) == set(check["dead"])
                assert {str(k): v for k, v in check["phase"].items()} == origin["actual_damage"]
                assert sum(check["phase"].values()) == check["boss"] > 0
                verified.append(i)
                paths.add(tuple(r["route"]))
                print(
                    "proof",
                    z,
                    i,
                    "hits",
                    check["boss"],
                    "death",
                    w["victory"],
                    "exit",
                    w["gate"],
                    "response",
                    w["frames"],
                    flush=True,
                )
            assert len(verified) == info["full"] and len(paths) == info["unique"]
            if z == first:
                assert q["validation"]["id"] in verified
            else:
                assert info["passed"] == (
                    len(verified) >= 3 and len(paths) >= 2 and len(rows) == 10
                )
                experiments.append(info)
            print(json.dumps(info), flush=True)
    assert experiments[-1]["passed"] and experiments[-1] == done["summary"]
    print(
        "PASS",
        len(experiments),
        "independent batches,",
        len(prior),
        "distinct assigned starts, final",
        experiments[-1]["full"],
        "/ 10 over",
        experiments[-1]["unique"],
        "routes",
        flush=True,
    )


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Use Python without -O")
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, default=Path.cwd())
    parser.add_argument("--all-gates", action="store_true")
    args = parser.parse_args()
    check(args.root, args.all_gates)
