"""Release only the new measurements and the byte-verified V5.5 inventory."""

from common56 import *
import ast, zipfile, sys, re, subprocess, tempfile
from release55 import artifact_files
from portable56 import sample


def compact(path):
    items = artifact_files() + [
        PKG / (n + ".py")
        for n in ["portable56", "risk56", "ledger56", "route56", "common56", "policy56"]
    ]
    items.append(CFG / "winner.json")
    small = []
    for a in "ABCD":
        t = next(
            r
            for r in trials("dev")
            if r["arm"] == a and r["status"] not in ("technical", "map_mismatch")
        )
        lines = []
        for r in stream(OUT / "dev" / t["file"]):
            if r["kind"] == "intro":
                continue
            if r["kind"] == "decision" and r["t"] >= 256:
                break
            if "state" in r:
                r["state"] = sample(r["state"])
            lines.append(r)
        small.append(
            dict(
                case={k: t[k] for k in ("id", "need", "limit", "arm")} | dict(status="excerpt"),
                data=lines,
            )
        )
    head = "SkulAgent-5.6/"
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for f in items:
            z.write(f, head + f.relative_to(ROOT).as_posix())
        z.writestr(head + "digests.json", json.dumps(manifest(items), indent=1))
        z.writestr(
            head + "agent.py",
            'from pathlib import Path\nimport sys\nsys.path.insert(0,str(Path(__file__).resolve().parent/"calibration/v56"))\nfrom portable56 import SkulAgent56\n',
        )
        z.writestr(
            head + "examples.jsonl.gz",
            gzip.compress(("\n".join(typed(r) for r in small) + "\n").encode(), mtime=0),
        )
        z.write(ROOT / "docs/V5.6-PORTABLE.md", head + "README.md")
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as scratch:
        with zipfile.ZipFile(path) as z:
            z.extractall(scratch)
        subprocess.run(
            [
                sys.executable,
                "-IB",
                "-c",
                'import sys;sys.path.insert(0,".");import agent,runpy;runpy.run_path("calibration/v56/portable56.py", run_name="__main__")',
            ],
            cwd=Path(scratch) / head,
            check=True,
        )


def main():
    assert __debug__
    prior = read(OUT / "v55-snapshot.json")
    assert len(prior) == 10148
    verify(prior)
    files = {ROOT / k for k in prior}
    for base in (OUT, CFG, PKG):
        for f in base.rglob("*"):
            if not f.is_file() or any(
                part in ("__pycache__", ".venv", ".ruff_cache")
                or part.startswith(("recomputed", "rerun"))
                for part in f.relative_to(base).parts
            ):
                continue
            assert f.suffix.lower() not in (".dll", ".exe", ".pyd", ".pyc", ".partial")
            files.add(f)
    for pattern in (
        "START-V56.md",
        "Reproduce-V56.ps1",
        "View-V56.cmd",
        "docs/V5.6*.md",
        "tests/test_*56.py",
    ):
        files.update(ROOT.glob(pattern))
    for f in files:
        assert f.resolve().is_relative_to(ROOT)
        if f.suffix == ".py":
            ast.parse(f.read_text("utf-8-sig"))
        if f.suffix == ".md":
            for url in re.findall(r"\]\(([^)]+)\)", f.read_text("utf-8-sig")):
                if url.startswith(("https:", "http:")):
                    continue
                local = (f.parent / url.split("#")[0]).resolve()
                assert local in files or local.is_dir(), (f, url)
    for lock in OUT.glob("*-lock.json"):
        v = read(lock)
        for n, h in v["files"].items():
            p = ROOT / n
            alt = OUT / "versions" / v["name"] / p.name
            if p.parent == PKG and alt.exists():
                p = alt
            assert p in files and sha(p) == h, p
    for p in OUT.glob("*/session.json"):
        v = read(p)
        check(v)
        for t in v["trials"]:
            path = p.parent / t["file"]
            assert path in files and sha(path) == t["sha256"]
    small = ROOT.parent / "SkulAgent-5.6.zip"
    big = ROOT.parent / "SkulGym-0.5.6-experiment.zip"
    compact(small)
    print("Archiving", len(files), "files", flush=True)
    with zipfile.ZipFile(big, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        for f in sorted(files):
            copy = f.suffix in (".zip", ".gz", ".npz", ".png")
            z.write(
                f,
                "SkulGym/" + f.relative_to(ROOT).as_posix(),
                compress_type=0 if copy else zipfile.ZIP_DEFLATED,
            )
    with zipfile.ZipFile(big) as z:
        assert len(z.infolist()) == len(files)
        for f in files:
            assert z.read("SkulGym/" + f.relative_to(ROOT).as_posix()) == f.read_bytes()
    print("all source and evidence files match", flush=True)
    for f in (small, big):
        print(f.name, f.stat().st_size, sha(f))


if __name__ == "__main__":
    main()
