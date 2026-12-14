"""Package the original archive plus only version-specific code, traces and proofs."""

from common53 import *
from portable53 import sensor
from pilot52 import sense_real
from zipfile import ZipFile, ZIP_DEFLATED
import ast, re, subprocess, tempfile


def example(t, phase):
    data = list(stream(OUT / phase / t["file"]))
    raw = [r for r in data if r["kind"] == "frame"]
    ids = t["ids"]
    pre = next(r for r in data if r["kind"] == "initial")
    s0 = [r["state"] for r in data if r["kind"] in ("spawn", "prep")][-1]
    init = dict(
        ids=ids, window=pre["window"], uses=pre["uses"], visible=pre["visible"], sensor=sensor(s0)
    )
    calls = []
    vx = 0
    dead = set()
    for d in [u for u in data if u["kind"] == "decision"]:
        frames = raw[d["t"] : d["t"] + 4]
        q = dict(vx=vx, keys=[v["key"] for v in frames], target=ids[d["slot"]], receipts=[])
        dt = 0
        for f in frames:
            s = f["state"]
            dt += s["dt"]
            v = sense_real(s, ids)
            dead.update(f["killed"])
            for k in dead:
                v["objects"][k] = None
            q["receipts"].append([sensor(s), v, f["dash"], [ids[k] for k in f["killed"]]])
        calls.append(q)
        vx = (s["footX"] - s0["footX"]) / dt
        s0 = s
    return dict(mode=t["arm"], trial=t["id"], initial=init, steps=calls)


def small(target):
    examples = []
    for arm in ["all", "urgent", "masked", "neural", "rule", "rule_hold", "neural_hold"]:
        phase = "coast" if arm.endswith("_hold") else "exam"
        ordered = [
            q
            for q in read(OUT / phase / "session.json")["trials"]
            if q["arm"] == arm
            and q.get("tracker", {}).get("peak")
            and q["status"] in ("clean", "damaged")
        ]
        for t in ordered:
            calls = [r for r in stream(OUT / phase / t["file"]) if r["kind"] == "decision"]
            if arm.endswith("_hold") and not any(q["held"] for q in calls):
                continue
            if arm not in ("neural", "rule") or any(q["changed"] for q in calls):
                break
        examples.append(example(t, phase))
    files = [
        "calibration/v53/" + n + ".py" for n in ("common53", "portable53", "threat53", "coast53")
    ] + ["calibration/v52/" + n + ".py" for n in ("common52", "pilot52", "score52")]
    files += [
        "src/skulgym/duel/signals.py",
        "calibration/v41/online41.py",
        "reports-v5/model/actor.npz",
        "reports-v5.1/model/active.npz",
        "reports-v5.1.1/model/defence.npz",
        "reports-v5.2/model/selected.npz",
        "reports-v5.3/model/guard.npz",
    ]
    base = "SkulAgent-5.3/"
    with ZipFile(target, "w", compression=ZIP_DEFLATED) as z:
        for p in files:
            z.write(ROOT / p, base + p)
        z.write(ROOT / "docs/V5.3-PORTABLE.md", base + "README.md")
        z.writestr(base + "examples.json", json.dumps(examples, separators=(",", ":")))
        z.writestr(base + "digests.json", json.dumps({p: sha(ROOT / p) for p in files}, indent=2))
        z.writestr(
            base + "agent.py",
            'from pathlib import Path\nimport sys\nsys.path.insert(0,str(Path(__file__).resolve().parent/"calibration/v53"))\nfrom portable53 import Controller\n',
        )
    with tempfile.TemporaryDirectory() as tmp:
        with ZipFile(target) as z:
            z.extractall(tmp)
        subprocess.run(
            [sys.executable, "-B", "calibration/v53/portable53.py"],
            cwd=Path(tmp) / base,
            check=True,
        )


def pack():
    old = read(OUT / "v52-snapshot.json")
    verify(old)
    assert len(old) == 6854
    paths = {ROOT / p for p in old}
    for d in (
        ROOT / "calibration/v53",
        ROOT / "src/skulgym/volley",
        ROOT / "volley-native",
        OUT,
        CFG,
    ):
        for f in d.rglob("*"):
            if not f.is_file() or any(
                s in ("target", "__pycache__", ".venv") or s.startswith(("recomputed", "rerun"))
                for s in f.relative_to(d).parts
            ):
                continue
            assert f.suffix not in {".pyc", ".pyd", ".exe", ".dll"}
            paths.add(f)
    for pat in (
        "docs/V5.3*.md",
        "START-V53.md",
        "Build-Volley.ps1",
        "View-V53*.cmd",
        "Reproduce-V53.ps1",
        "tests/test_volley53.py",
    ):
        paths.update(ROOT.glob(pat))
    for path in paths:
        assert path.resolve().is_relative_to(ROOT)
        if path.suffix == ".py":
            ast.parse(path.read_text(encoding="utf-8-sig"))
        if path.suffix == ".md":
            for link in re.findall(r"\]\(([^)]+)\)", path.read_text(encoding="utf-8-sig")):
                if link.startswith(("https://", "http://")):
                    continue
                p = (path.parent / link.split("#")[0]).resolve()
                assert p.exists() and (p.is_dir() or p in paths), (path, link)
    for k in ("exam", "timing", "follow", "supplement"):
        files = read(OUT / (k + "-lock.json"))["files"]
        verify(files)
        assert all(ROOT / x in paths for x in files)
    for p in OUT.glob("*/session.json"):
        m = read(p)
        check(m)
        for t in m["trials"]:
            f = p.parent / t["file"]
            assert f in paths and sha(f) == t["sha256"]
    print("validated", len(paths), "files, links, assignments, model seals", flush=True)
    compact = ROOT.parent / "SkulAgent-5.3.zip"
    small(compact)
    full = ROOT.parent / "SkulGym-0.5.3-experiment.zip"
    with ZipFile(full, "w", compression=ZIP_DEFLATED, compresslevel=4) as z:
        for p in sorted(paths):
            z.write(p, "SkulGym/" + p.relative_to(ROOT).as_posix())
    with ZipFile(full) as z:
        for p in sorted(paths):
            assert z.read("SkulGym/" + p.relative_to(ROOT).as_posix()) == p.read_bytes(), p
    print("Every archived file matches the verified source")
    for p in (compact, full):
        print(p.name, p.stat().st_size, sha(p))


if __name__ == "__main__":
    pack()
