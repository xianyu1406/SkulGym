"""Resumable CPU preparation for the second contact ablation.
The immutable cast01 grouping is reused, including the same per-seed folds.
Older evaluation folds are development diagnostics. New blind games stay separate.
"""

from basech import *
from cast_data import fold, collect, HEADS
from shutil import copyfile


def put(path, value):
    if path.exists():
        if read(path) != json.loads(typed(value)):
            raise RuntimeError(str(path))
    else:
        seal(path, value)


def merge(target, extra):
    root = LOG / "cast" / target
    base = LOG / "cast/cast01"
    orig = read(base / "plan.json")
    dataset = read(base / "summary.json")
    assert list(HEADS) == orig["windows"]
    assert all(p["fold"] == fold(p["seed"]) for p in dataset)
    roles = orig["roles"]
    duplicate = set(r["sha"] for r in dataset)
    later = []
    excluded = []
    for group in extra:
        spec = read(lockfile(group))
        assert spec["kind"] == "chapter-dev"
        for v in runs(group):
            if v["status"] == "technical":
                excluded.append(
                    dict(n=group, i=v["id"], kind="technical", reason=v.get("error", ""))
                )
                continue
            path = batch(group) / v["file"]
            assert sha(path) == v["sha256"] and v["sha256"] not in duplicate
            duplicate.add(v["sha256"])
            later.append(
                dict(
                    n=group,
                    i=v["id"],
                    seed=v["seed"],
                    fold=fold(v["seed"]),
                    source=str(path.relative_to(ROOT)),
                    sha=sha(path),
                    file=f"{group}-{v['id']}.npz",
                )
            )
    root.mkdir(parents=True, exist_ok=True)
    put(
        root / "plan.json",
        dict(
            roles=roles,
            original=sha(base / "summary.json"),
            windows=HEADS,
            append=later,
            exclude=excluded,
            source=manifest(
                [
                    BASE / k
                    for k in ("cast_data.py", "expand_contacts.py", "forecast.py", "fit_contact.py")
                ]
            ),
            task="Estimate 4/10/22 tick real contact, including absorbed/evaded. No guaranteed avoidance, no action labels.",
            gate="AP 18/56/26 from validation only. Require positive gain over archived baseline, AP10 degradation <0.005, Brier10 <=1.08x reference. No evaluation on future blind starts before freeze.",
            seeds=3,
            epochs=22,
        ),
    )
    results = []
    for previous in dataset:
        p = base / previous["file"]
        dst = root / p.name
        assert sha(p) == previous["hash"]
        if not dst.exists():
            copyfile(p, dst)
        assert sha(dst) == previous["hash"]
        results.append(previous)
    for rec in later:
        f = ROOT / rec["source"]
        dst = root / rec["file"]
        receipt = dst.with_suffix(".json")
        if receipt.exists():
            ready = read(receipt)
            assert all(ready[k] == v for k, v in rec.items()) and sha(dst) == ready["hash"]
        else:
            v = read(f.parent / "session.json")["trials"][rec["i"]]
            data, info = collect(f, v)
            tmp = dst.with_suffix(".part")
            with tmp.open("wb") as out:
                np.savez_compressed(out, **data)
            if dst.exists():
                assert sha(dst) == sha(tmp)
            else:
                tmp.rename(dst)
            ready = rec | info | dict(hash=sha(dst))
            seal(receipt, ready)
            del data
        results.append(ready)
        print(rec["n"], rec["i"], ready["rows"], ready["positive10"], flush=True)
    put(root / "summary.json", results)
    if not (root / "summary.csv").exists():
        csvout(root / "summary.csv", results)
    print(
        "prepared",
        len(results),
        sum(q["rows"] for q in results),
        len(set(q["seed"] for q in results)),
    )


if __name__ == "__main__":
    merge(sys.argv[1], sys.argv[2:])
