"""Independent extraction of masked Unity animation samples, without game imports."""

from pathlib import Path
import json, gzip, sys, math, hashlib
from collections import Counter, defaultdict


def verify(root, n, i):
    data = root / "reports-normal" / "runs" / n
    ticket = json.loads((data / "session.json").read_bytes())["trials"][i]
    assert ticket.get("sha256")
    file = data / ticket["file"]
    with file.open("rb") as f:
        assert hashlib.file_digest(f, "sha256").hexdigest() == ticket["sha256"]
    counts = Counter()
    units = {}
    acquired = []
    warning = []
    example = []
    full = 0
    end = 0
    marked = 0
    with gzip.open(file, "rb") as f:
        for line in f:
            if not (line.startswith(b'{"kind":"frame"') or line.startswith(b'{"kind":"spawn"')):
                continue
            q = json.loads(line)
            s = q["state"]
            t = s["frame"]
            if q.get("nonfinite_fields"):
                warning.append([t, q["nonfinite_fields"]])
            codes = s.get("enemyClockState")
            full += 1
            end = t
            if codes is not None:
                marked += 1
            for j, uid in enumerate(s["enemyIds"]):
                kind = s["enemyNames"][j]
                clip = s["enemyMotionClips"][j]
                age = s["enemies"][13 * j + 10]
                code = codes[j] if codes is not None else -1
                assert age is None or math.isfinite(age)
                if codes is not None:
                    assert len(codes) == len(s["enemyIds"])
                    assert code in range(5) and ((age is None) == (code > 1))
                if kind == "AwakenLeiana":
                    r = units.setdefault(
                        uid,
                        dict(
                            uid=uid,
                            first=t,
                            last=t,
                            missing=0,
                            resumed=None,
                            codes=Counter(),
                            samples=[],
                        ),
                    )
                    r["last"] = t
                    r["codes"][code] += 1
                    if age is None:
                        r["missing"] += 1
                        if len(r["samples"]) < 3:
                            r["samples"].append([t, clip, code])
                    elif r["resumed"] is None and r["missing"] and code == 1:
                        r["resumed"] = t
                if age is None:
                    counts[kind] += 1
                    if len(example) < 6:
                        example.append([t, kind, clip, code])
            if s.get("motionClockState", 0) >= 2:
                assert s["motionTime"] is None
    assert end == ticket["frames"]
    return dict(
        episode=n,
        trial=i,
        frames=end,
        sha=ticket["sha256"],
        mask_rows=marked,
        frames_including_spawn=full,
        missing_by_type=counts,
        awakened=list(units.values()),
        example=example,
        other_nonfinite=len(warning),
        diagnostics=warning[:5],
        status=ticket["status"],
    )


if __name__ == "__main__":
    root = Path.cwd()
    name = sys.argv[1]
    idx = int(sys.argv[2])
    val = verify(root, name, idx)
    target = root / "reports-normal" / "sensor" / f"{name}-{idx}.json"
    target.parent.mkdir(exist_ok=True, parents=True)
    with target.open("x", encoding="utf8") as f:
        json.dump(val, f, indent=1)
    print(val)
