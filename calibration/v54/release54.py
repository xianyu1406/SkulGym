"""Bundle only version-owned files and verified V5.3 inventory. No game archive or profile."""

from common54 import *
from portable54 import Controller, test_sample, actors
from evidence54 import receipt
from pilot52 import History
import ast, re, zipfile, subprocess, tempfile


def sensor(s):
    columns = "frame enemyCount enemyIds enemyNames enemyMotionClips enemies x y vx vy footX footY bodyHeight halfWidth dashReady dashCd facing motionClip actionType motionTime hp taken grounded airJumpCount playerId rays orbs events dt".split()
    return {k: s[k] for k in columns}


def sample(t, phase):
    rows = list(stream(OUT / phase / t["file"]))
    spawn = sensor(rows[0]["state"])
    s = spawn
    h = History()
    for r in rows[1:]:
        if r["kind"] != "prep":
            break
        post = sensor(r["state"])
        d = receipt(s, post, {})
        h.tick(d["dash"], post["dashReady"])
        s = post
    setup = dict(
        s=s,
        ids=t["ids"],
        task=t["task"],
        scope=t["panel"],
        window=h.window,
        uses=h.uses,
        spawn=spawn,
    )
    f = [r for r in rows if r["kind"] == "frame"]
    calls = []
    for d in [u for u in rows if u["kind"] == "decision"]:
        span = f[d["t"] : d["t"] + 4]
        target = t["ids"][d["slot"]] if phase == "A" else d["slot"]
        calls.append(
            dict(
                target=target,
                keys=[q["key"] for q in span],
                states=[sensor(q["state"]) for q in span],
            )
        )
    return dict(
        mode=t["arm"],
        phase=phase,
        trial=t["id"],
        recorded=phase not in ("H", "R"),
        setup=setup,
        calls=calls,
    )


def examples():
    data = []
    for phase in ("A", "B", "C", "X"):
        cases = refphase(phase)
        for arm in sorted(set(t["arm"] for t in cases)):
            if phase == "X" and arm == "tuned":
                continue
            t = next(
                t
                for t in cases
                if t["arm"] == arm
                and t["status"] in ("clean", "damaged")
                and (phase != "B" or t["seed"] == 6)
            )
            data.append(sample(t, phase))
    return data


def compact(target):
    files = [
        ROOT / "calibration/v54" / (q + ".py")
        for q in (
            "portable54",
            "evidence54",
            "cap54",
            "controls54",
            "pilot54",
            "navigation54",
            "adjust54",
            "common54",
        )
    ]
    files += [CFG / q for q in ["selected.json", "utility.json", "enemies.json"]]
    files += [
        ROOT / q
        for q in (
            "configs/v2/motion.json",
            "src/skulgym/tactics/utility.py",
            "src/skulgym/duel/signals.py",
            "calibration/v53/common53.py",
            "calibration/v53/threat53.py",
            "calibration/v53/coast53.py",
            "calibration/v52/common52.py",
            "calibration/v52/pilot52.py",
            "calibration/v41/online41.py",
            "reports-v5/model/actor.npz",
            "reports-v5.1/model/active.npz",
            "reports-v5.1.1/model/defence.npz",
            "reports-v5.2/model/selected.npz",
            "reports-v5.3/model/guard.npz",
            "reports-v5.4/critic/critic.pt",
        )
    ]
    head = "SkulAgent-5.4/"
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for p in files:
            z.write(p, head + p.relative_to(ROOT).as_posix())
        z.writestr(head + "digests.json", json.dumps(manifest(files), indent=1))
        z.writestr(head + "examples.json", say(examples()))
        z.writestr(
            head + "agent.py",
            'from pathlib import Path\nimport sys\nsys.path.insert(0,str(Path(__file__).resolve().parent/"calibration/v54"))\nfrom portable54 import Controller\n',
        )
        z.write(ROOT / "docs/V5.4-PORTABLE.md", head + "README.md")
    with tempfile.TemporaryDirectory() as d:
        with zipfile.ZipFile(target) as z:
            z.extractall(d)
        subprocess.run(
            [sys.executable, "-B", "calibration/v54/portable54.py"], cwd=Path(d) / head, check=True
        )


def build():
    old = read(OUT / "v53-snapshot.json")
    verify(old)
    assert len(old) == 7654
    paths = {ROOT / n for n in old}
    for d in (
        CFG,
        OUT,
        ROOT / "tactics-native",
        ROOT / "course-native",
        ROOT / "calibration/v54",
        ROOT / "src/skulgym/tactics",
    ):
        for p in d.rglob("*"):
            if not p.is_file() or any(
                k in (".venv", "target", "__pycache__") or k.startswith(("recomputed", "rerun"))
                for k in p.relative_to(d).parts
            ):
                continue
            assert p.suffix not in (".pyd", ".dll", ".exe", ".pyc")
            paths.add(p)
    for pattern in (
        "./START-V54.md",
        "docs/V5.4*.md",
        "Build-Course.ps1",
        "Build-Tactics.ps1",
        "Reproduce-V54.ps1",
        "View-V54.cmd",
        "tests/test_tactics54.py",
    ):
        paths.update(ROOT.glob(pattern))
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
    for p in OUT.glob("*-lock.json"):
        m = read(p)
        verify(m["files"])
        assert all(ROOT / v in paths for v in m["files"])
    for p in OUT.glob("*/session.json"):
        m = read(p)
        check(m)
        for t in m["trials"]:
            f = p.parent / t["file"]
            assert f in paths and sha(f) == t["sha256"]
    small = ROOT.parent / "SkulAgent-5.4.zip"
    big = ROOT.parent / "SkulGym-0.5.4-experiment.zip"
    compact(small)
    print("packing", len(paths), "files", flush=True)
    with zipfile.ZipFile(big, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=4) as z:
        for p in sorted(paths):
            z.write(p, "SkulGym/" + p.relative_to(ROOT).as_posix())
    with zipfile.ZipFile(big) as z:
        for p in paths:
            assert z.read("SkulGym/" + p.relative_to(ROOT).as_posix()) == p.read_bytes(), p
    print("every member matches")
    for p in (small, big):
        print(p.name, p.stat().st_size, sha(p))


if __name__ == "__main__":
    build()
