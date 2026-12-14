"""Offline public verifier. Standard Python 3.11+ only, no client or GPU.
The ZIP is data. No code is imported from user-provided archives.
"""

from pathlib import Path
import sys, json, argparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive
from audit import inspect_group
from proof import judge


def check(root, extract=False):
    a = Archive(root)
    report = a.read("OFFLINE.json")
    for path, digest in report["sha256"].items():
        rel = Path(path)
        assert not rel.is_absolute() and ".." not in rel.parts and not rel.drive
        if not a.z:
            assert (a.path / rel).resolve().is_relative_to(a.path.resolve())
        assert a.hash(path) == digest, path
    result = []
    print("checked", len(report["sha256"]), "assets", flush=True)
    for group in report["cohorts"]:
        n = group["name"]
        src = a.read("reports-normal/registration/" + n + ".json")
        db = a.read("reports-normal/runs/" + n + "/session.json")
        assert src["entry"] == "entry" and src["mode"] == "normal" and not src["skip_story"]
        assert len(db["trials"]) == len(src["plan"])
        for key in ("files", "dependencies"):
            for k, d in src[key].items():
                assert report["sha256"][k] == d
        for row, ticket in zip(db["trials"], src["plan"], strict=True):
            assert all(row[k] == v for k, v in ticket.items())
            if row["sha256"]:
                k = "reports-normal/runs/" + n + "/" + row["file"]
                assert row["sha256"] == report["sha256"][k]
        if extract:
            continue
        fresh = inspect_group(a, n)
        saved = a.read("reports-normal/results/" + n + "/" + group["report"] + ".json")
        assert json.loads(json.dumps(fresh)) == saved, (
            n,
            "score changed; inspect before accepting",
        )
        for r in fresh:
            verdict = judge(r)
            item = dict(
                id=r["id"],
                seed=r["seed"],
                batch=n,
                status=r["label"],
                score=verdict["reason"],
                normal=verdict["victory"],
                issues=r["warnings"],
                passed=[
                    q["key"]
                    for q in verdict["stages"]
                    if q["status"] == "passed" and not r["warnings"]
                ],
            )
            result.append(item)
            if verdict["victory"]:
                replay = a.read(f"reports-normal/recomputed/{n}/redact-{r['id']}.json")
                assert replay["source"] == r["raw"] and replay["policy"] == src["signature"]
                assert replay["entire"] and replay["redacted"] and replay["checked"] == r["frames"]
        print(
            n,
            len(fresh),
            "assigned",
            "verified victories",
            sum(judge(v)["victory"] for v in fresh),
            flush=True,
        )
    if a.z:
        a.z.close()
    return dict(integrity_only=extract, attempts=result)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Do not use optimized mode for acceptance")
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path, nargs="?", default=Path.cwd())
    p.add_argument("--integrity-only", action="store_true")
    p.add_argument("--output", type=Path)
    a = p.parse_args()
    out = check(a.root, a.integrity_only)
    if a.output:
        with a.output.open("x", encoding="utf8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
