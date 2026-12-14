"""Build source archive from the verified previous manifest and version-owned files only."""

import ast, re, tempfile, subprocess, json
from zipfile import ZipFile, ZIP_DEFLATED
from common52 import *
from pilot52 import sense_real


def examples():
    samples = []
    for arm in ["near", "nearest_live", "urgent", "all", "masked"]:
        t = next(
            t
            for t in read(OUT / "exam/session.json")["trials"]
            if t["arm"] == arm and t["status"] in ("clean", "damaged")
        )
        tape = lines(OUT / "exam" / t["file"])
        start = next(d for d in tape if d["kind"] == "initial")
        prev = start["visible"]
        head = [r for r in tape if r["kind"] in ("spawn", "prep")][-1]["state"]
        frames = [r for r in tape if r["kind"] == "frame"]
        ids = t["ids"]
        setup = dict(ids=ids, window=start["window"], uses=start["uses"])
        calls = []
        vx = 0
        dead = set()
        for q in (v for v in tape if v["kind"] == "decision"):
            span = frames[q["t"] : q["t"] + 4]
            entry = dict(
                input=[prev, head["dashCd"], vx],
                target=ids[q["slot"]],
                keys=[r["key"] for r in span],
                receipts=[],
            )
            dt = 0
            for r in span:
                s = r["state"]
                dt += s["dt"]
                dead.update(r["killed"])
                prev = sense_real(s, ids)
                for k in dead:
                    prev["objects"][k] = None
                entry["receipts"].append([prev, r["dash"], [ids[i] for i in r["killed"]]])
            calls.append(entry)
            vx = (s["footX"] - head["footX"]) / dt
            head = s
        samples.append(dict(arm=arm, id=t["id"], setup=setup, calls=calls))
    return samples


def compact(out):
    paths = [
        "calibration/v52/" + f + ".py" for f in ("pilot52", "common52", "score52", "portable52")
    ]
    paths += [
        "calibration/v41/online41.py",
        "calibration/v51/policy51.py",
        "src/skulgym/duel/signals.py",
        "reports-v5/model/actor.npz",
        "reports-v5.1/model/active.npz",
        "reports-v5.1.1/model/defence.npz",
        "reports-v5.2/model/selected.npz",
    ]
    base = "SkulAgent-5.2/"
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as z:
        for rel in paths:
            z.write(ROOT / rel, base + rel)
        z.writestr(base + "digests.json", json.dumps({p: sha(ROOT / p) for p in paths}, indent=2))
        z.writestr(base + "examples.json", json.dumps(examples(), separators=(",", ":")))
        z.writestr(
            base + "calibration/v51/common51.py",
            'from common52 import ROOT,read\nOUT=ROOT/"reports-v5.1"\ndef verify_low():\n    import numpy as np\n    with np.load(ROOT/"reports-v5/model/actor.npz",allow_pickle=False)as data:return dict(data)\n',
        )
        z.write(ROOT / "docs/V5.2-PORTABLE.md", base + "README.md")
        z.writestr(
            base + "agent.py",
            'import sys\nfrom pathlib import Path\nsys.path.insert(0,str(Path(__file__).resolve().parent/"calibration/v52"))\nfrom portable52 import Controller\n',
        )
    with tempfile.TemporaryDirectory() as tmp:
        with ZipFile(out) as z:
            z.extractall(tmp)
        subprocess.run(
            [sys.executable, "-B", "calibration/v52/portable52.py"],
            cwd=Path(tmp) / base,
            check=True,
        )


def release():
    old = read(OUT / "v511-snapshot.json")
    verify(old)
    paths = {ROOT / x for x in old}
    for folder in (
        OUT,
        ROOT / "src/skulgym/mob",
        ROOT / "calibration/v52",
        ROOT / "mob-native",
        CFG,
    ):
        for f in folder.rglob("*"):
            parts = f.relative_to(folder).parts
            if any(
                p in ("target", "__pycache__", ".venv") or p.startswith(("recomputed", "rerun"))
                for p in parts
            ):
                continue
            if f.is_file():
                assert f.suffix not in (".dll", ".exe", ".pyc", ".pyd")
                paths.add(f)
    for pat in (
        "docs/V5.2*.md",
        "START-V52.md",
        "Reproduce-V52.ps1",
        "View-V52.cmd",
        "Build-Mob.ps1",
        "tests/test_mob52.py",
    ):
        paths.update(ROOT.glob(pat))
    for f in paths:
        assert f.resolve().is_relative_to(ROOT)
        if f.suffix == ".py":
            ast.parse(f.read_text(encoding="utf-8-sig"))
        if f.suffix == ".md":
            for dest in re.findall(r"\]\(([^)]+)\)", f.read_text(encoding="utf-8-sig")):
                if dest.startswith(("http://", "https://")):
                    continue
                target = (f.parent / dest.split("#")[0]).resolve()
                assert target.exists() and (target.is_dir() or target in paths), (f, dest)
    for key in ("exam", "timing"):
        hashes = read(OUT / (key + "-lock.json"))["files"]
        verify(hashes)
        assert all(ROOT / p in paths for p in hashes)
    small = ROOT.parent / "SkulAgent-5.2.zip"
    compact(small)
    full = ROOT.parent / "SkulGym-0.5.2-experiment.zip"
    print("packaging", len(paths), "files", flush=True)
    with ZipFile(full, "w", compression=ZIP_DEFLATED, compresslevel=4) as z:
        for p in sorted(paths):
            z.write(p, "SkulGym/" + p.relative_to(ROOT).as_posix())
    with ZipFile(full) as z:
        for p in sorted(paths):
            assert z.read("SkulGym/" + p.relative_to(ROOT).as_posix()) == p.read_bytes(), p
    print("every member matches the verified source")
    for f in (small, full):
        print(f.name, f.stat().st_size, sha(f))


if __name__ == "__main__":
    release()
