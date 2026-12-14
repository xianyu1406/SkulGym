"""All chapter research is additive. Earlier source, weights and evidence are immutable."""

from pathlib import Path
import os, sys, time, shutil, zipfile, re

ROOT = next(p for p in Path(__file__).resolve().parents if (p / "START-V56.md").is_file())
sys.path.insert(0, str(ROOT / "calibration/v56"))
from common56 import *
from common56 import OUT as PREV, trials as prior_trials
from freeze56 import prior

BASE = ROOT / "calibration/normal"
LOG = ROOT / "reports-normal"
CONF = ROOT / "configs/normal"
WORK = ROOT.parents[1] / "work/chapter1"
CLIENT = ROOT / "calibration/v4live"
AVATAR = ROOT / "calibration/v55surface"
ORIGINAL = "66256375394e596dadfdaaba311d2f363901c03e2ac120b5c91964f6bf569b17"
ORDER = LOG / "registration"
TARGET = ROOT / "STATUS-NORMAL.md"
LIMITS = dict(room=3800, transition=460, recovery=200, control=10, stall=480)
HARD = ("18", "31", "34", "09", "21", "33")
DEV = HARD + ("07",)
REST = ("02", "10", "16", "17", "25", "27")
EDGES = "18 31 34 09 21 33 07".split()
# Pools of layout-level holdouts are locked before any control development.
HOLDOUT = (
    ("03", "04", "19"),
    ("08", "14", "26"),
    ("05", "20", "32"),
    ("00", "24", "29"),
    ("01", "13", "28"),
)


def fingerprint(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def batch(name):
    if not re.fullmatch("[a-zA-Z0-9_-]{1,55}", name):
        raise ValueError(name)
    return LOG / "runs" / name


def lockfile(name):
    batch(name)
    return ORDER / (name + ".json")


def seal(p, data):
    if p.exists():
        raise FileExistsError(p)
    atomic(p, data)


def note(name, st, detail, done=None, total=None, resume="", **more):
    entry = dict(
        stage=name,
        status=st,
        detail=detail,
        time=now(),
        done=done,
        total=total,
        resume=resume,
        **more,
    )
    atomic(LOG / "progress.json", entry)
    if st != "running" or (done and done % 10 == 0):
        with (LOG / "journal.jsonl").open("a", encoding="utf8") as f:
            f.write(typed(entry) + "\n")
    path = TARGET.with_suffix(".tmp")
    h = "# SkulGym · 普通模式自主通关研发\n\n"
    h += "**" + st + "**　" + name + "　" + entry["time"] + "\n\n" + detail + "\n\n"
    if total is not None:
        h += f"当前分配已结束 {done}/{total}，成功与失败均保留。\n\n"
    h += "[任务原文](reports-normal/TASK.md) · [进度数据](reports-normal/progress.json) · [登记](reports-normal/registration) · [真机记录](reports-normal/runs) · [工作记录](reports-normal/journal.jsonl) · [基线](STATUS.md)\n\n"
    h += "完整成绩只计自然开局且同局抵达游戏胜利事件的正常模式。未结束的试次不可作为胜率。\n\n"
    if resume:
        h += (
            "若任务意外中断，先确认上一客户端和进程归属、隔离及清理记录。工程根目录恢复命令如下。\n\n```powershell\n"
            + resume
            + "\n```\n"
        )
    path.write_text(h, encoding="utf8")
    path.replace(TARGET)


def cue(name):
    return f".\\Run-Normal.ps1 -Batch {name}"


def existing():
    seen = prior()
    for f in (ROOT / "reports-ch1/registration").glob("*.json"):
        seen.update(z["seed"] for z in read(f)["plan"])
    for p in PREV.glob("*-order.json"):
        seen.update(r["seed"] for r in read(p))
    for p in ORDER.glob("*.json"):
        seen.update(r["seed"] for r in read(p)["plan"])
    return seen


def new_seeds(n, rng):
    used = existing()
    out = []
    while len(out) < n:
        a = rng.randrange(10000000, 1999999999)
        if a not in used:
            used.add(a)
            out.append(a)
    return out


def audit():
    f = ROOT.parent / "SkulGym-0.5.6-experiment.zip"
    assert fingerprint(f) == ORIGINAL
    saved = {}
    with zipfile.ZipFile(f) as z:
        for name in z.namelist():
            assert name.startswith("SkulGym/")
            rel = name[len("SkulGym/") :]
            assert (ROOT / rel).resolve().is_relative_to(ROOT)
            assert not (ROOT / rel).is_symlink()
            h = hashlib.sha256(z.read(name)).hexdigest()
            assert fingerprint(ROOT / rel) == h, rel
            saved[rel] = h
    assert len(saved) == 11386
    seal(LOG / "baseline.json", saved)
    print("BASELINE", len(saved), ORIGINAL)


def getdata(name, require=True):
    meta = read(batch(name) / "session.json")
    if require:
        check(meta)
    return meta


def runs(name, require=True):
    return getdata(name, require)["trials"]


def freeze(name, rows, kind, reason, rng=None, extras=(), **fields):
    out = lockfile(name)
    assert not out.exists() and not batch(name).exists() and rows
    old = read(LOG / "baseline.json")
    dependencies = {
        k: v
        for k, v in old.items()
        if k.startswith(("calibration/", "configs/", "src/"))
        and k.endswith((".py", ".npz", ".dll", ".json", ".cs"))
        or k in ["reports-v5/model/actor.npz", "reports-v5.3/model/guard.npz"]
    }
    verify(dependencies)
    capsule = LOG / "versions" / name
    capsule.mkdir(exist_ok=False, parents=True)
    frozen = []
    for q in [
        *BASE.glob("*.py"),
        *BASE.glob("*.cs"),
        *BASE.glob("*.json"),
        *CONF.glob("*.json"),
        *CONF.glob("*.npz"),
        *extras,
    ]:
        key = q.relative_to(ROOT)
        target = capsule / key
        target.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(q, target)
        frozen.append(target)
    hashes = manifest(frozen + [LOG / "TASK.md", LOG / "baseline.json", ROOT / "Run-Normal.ps1"])
    item = dict(
        name=name,
        time=now(),
        kind=kind,
        reason=reason,
        limits=LIMITS,
        signature=hashlib.sha256(typed(hashes).encode()).hexdigest(),
        files=hashes,
        dependencies=dependencies,
        plan=rows,
        rng_after=rng.getstate() if rng else None,
        **fields,
    )
    seal(out, item)
    print("SEALED", name, len(rows), sha(out), flush=True)
    note(name, "registered", reason, 0, len(rows), cue(name), lock=sha(out))


def admission(name, n, seeding):
    rng = random.Random(seeding)
    rows = [dict(seed=k, arm="scan", name="admission") for k in new_seeds(n, rng)]
    freeze(
        name,
        rows,
        "survey",
        "只确认首个可控状态和布局，不作战。不看后续路线。无需缩放或重采样。",
        rng,
        seed=seeding,
    )


if __name__ == "__main__":
    assert __debug__
    if sys.argv[1] == "base":
        for p in (ORDER, LOG / "runs", LOG / "versions"):
            p.mkdir(exist_ok=True)
        note(
            "baseline",
            "核验中",
            "逐个核对 V5.6 发布工程的内容与指纹。",
            resume=".venv\\Scripts\\python.exe calibration/normal/basech.py base",
        )
        audit()
        note("baseline", "通过", "V5.6 原件已逐一核验。保留当前 A、B、C、D 的全部测量。")
    if sys.argv[1] == "scan":
        admission(sys.argv[2], int(sys.argv[3]), int(sys.argv[4]))
