"""V5.5 archival release. No game, saves, virtual environments, compiler caches or private logs."""

from common55 import *
from portable55 import sample, SkulAgent55
import tempfile, zipfile, ast, subprocess, re


def artifact_files():
    files = [
        ROOT / "calibration/v54" / (s + ".py")
        for s in ("common54", "evidence54", "pilot54", "navigation54", "adjust54", "controls54")
    ]
    files += [
        PKG / (q + ".py")
        for q in (
            "common55",
            "travel55",
            "control55",
            "progress55",
            "episode55",
            "portable55",
            "surface55",
        )
    ]
    files += [CFG / f for f in ("profiles.json", "critic.npz", "student.npz")]
    files += [C54 / f for f in ("enemies.json", "utility.json")]
    files += [
        ROOT / f
        for f in (
            "configs/v2/motion.json",
            "src/skulgym/tactics/utility.py",
            "src/skulgym/duel/signals.py",
            "calibration/v53/common53.py",
            "calibration/v53/threat53.py",
            "calibration/v52/common52.py",
            "calibration/v52/pilot52.py",
            "calibration/v41/online41.py",
            "reports-v5/model/actor.npz",
            "reports-v5.3/model/guard.npz",
        )
    ]
    return files


def samples(phases):
    done = set()
    for p in phases:
        for t in read(OUT / p / "session.json")["trials"]:
            if t["status"] in ("technical", "map_mismatch") or t["arm"] in done:
                continue
            rows = []
            for r in stream(OUT / p / t["file"]):
                if r["kind"] == "intro":
                    continue
                if r["kind"] == "decision" and r["t"] >= 144:
                    break
                if "state" in r:
                    r["state"] = sample(r["state"])
                rows.append(r)
            if len(rows) < 140:
                continue
            done.add(t["arm"])
            yield dict(
                case={k: t[k] for k in ("arm", "need", "limit", "id")}
                | dict(phase=p, status="excerpt"),
                data=rows,
            )


def slim(path, phases=("K1", "D3")):
    files = artifact_files()
    head = "SkulAgent-5.5/"
    records = list(samples(phases))
    assert {q["case"]["arm"] for q in records} == set(SkulAgent55.MODES)
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for file in files:
            z.write(file, head + file.relative_to(ROOT).as_posix())
        z.writestr(head + "digests.json", json.dumps(manifest(files), indent=1))
        z.writestr(
            head + "agent.py",
            'from pathlib import Path\nimport sys\nsys.path.insert(0,str(Path(__file__).resolve().parent/"calibration/v55"))\nfrom portable55 import SkulAgent55\n',
        )
        z.writestr(
            head + "examples.jsonl.gz",
            gzip.compress(("\n".join(say(r) for r in records) + "\n").encode(), mtime=0),
        )
        z.write(ROOT / "docs/V5.5-PORTABLE.md", head + "README.md")
    with tempfile.TemporaryDirectory() as d:
        with zipfile.ZipFile(path) as z:
            z.extractall(d)
        subprocess.run(
            [
                sys.executable,
                "-IB",
                "-c",
                'import sys;sys.path.insert(0,".");import agent,runpy;runpy.run_path("calibration/v55/portable55.py",run_name="__main__")',
            ],
            cwd=Path(d) / head,
            check=True,
        )


def release():
    assert __debug__
    history = read(OUT / "v54-snapshot.json")
    verify(history)
    assert len(history) == 8945
    members = {ROOT / n for n in history}
    for d in [OUT, CFG, PKG, ROOT / "passage-native", ROOT / "src/skulgym/room"]:
        for f in d.rglob("*"):
            parts = f.relative_to(d).parts
            if not f.is_file() or any(
                n.startswith(("recomputed", "rerun"))
                or n in ("__pycache__", "target", ".ruff_cache", ".venv")
                for n in parts
            ):
                continue
            assert f.suffix.lower() not in (".exe", ".dll", ".pyd", ".pyc", ".partial", ".tmp")
            members.add(f)
    members.update(
        ROOT / "calibration/v55surface" / name
        for name in ("Surface.cs", "build.ps1", "bin/SkulGym.dll")
    )
    for pattern in (
        "START-V55.md",
        "docs/V5.5*.md",
        "Build-Passage.ps1",
        "Reproduce-V55.ps1",
        "View-V55.cmd",
        "tests/test_*55.py",
    ):
        members.update(ROOT.glob(pattern))
    for f in members:
        assert f.resolve().is_relative_to(ROOT)
        if f.suffix == ".py":
            ast.parse(f.read_text(encoding="utf-8-sig"))
        if f.suffix == ".md":
            for raw in re.findall(r"\]\(([^)]+)\)", f.read_text(encoding="utf-8-sig")):
                if raw.startswith(("https://", "http://")):
                    continue
                referred = (f.parent / raw.split("#", 1)[0]).resolve()
                assert referred.exists() and (referred.is_dir() or referred in members), (f, raw)
    for f in OUT.glob("*-lock.json"):
        m = read(f)
        for n, h in m["files"].items():
            entry = ROOT / n
            if entry.parent == PKG:
                entry = OUT / "versions" / m["name"] / entry.name
            assert entry in members and sha(entry) == h, entry
    for f in OUT.glob("*/session.json"):
        m = read(f)
        check(m)
        for t in m["trials"]:
            raw = f.parent / t["file"]
            assert raw in members and sha(raw) == t["sha256"]
    compact = ROOT.parent / "SkulAgent-5.5.zip"
    slim(compact)
    big = ROOT.parent / "SkulGym-0.5.5-experiment.zip"
    print("Archiving", len(members), "files", flush=True)
    with zipfile.ZipFile(big, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        for f in sorted(members):
            codec = (
                zipfile.ZIP_STORED
                if f.suffix in (".zip", ".gz", ".npz", ".png")
                else zipfile.ZIP_DEFLATED
            )
            z.write(f, "SkulGym/" + f.relative_to(ROOT).as_posix(), compress_type=codec)
    with zipfile.ZipFile(big) as z:
        assert len(z.namelist()) == len(members)
        for f in members:
            assert z.read("SkulGym/" + f.relative_to(ROOT).as_posix()) == f.read_bytes(), f
    print("all source and evidence files match")
    for f in (big, compact):
        print(f.name, f.stat().st_size, sha(f))


if __name__ == "__main__":
    release()
