"""Content-addressed increment over the V5.6 release and a separate standard-library
verification bundle. Never include live saves, a game installation or virtual envs.
"""

from basech import *
import ast, tempfile, subprocess, io, csv, zipfile


def files_in(directory):
    for p in sorted(directory.rglob("*")):
        if any(
            v in ("__pycache__", ".ruff_cache", ".pytest_cache", ".git", ".venv")
            for v in p.relative_to(directory).parts
        ):
            continue
        if (
            p.is_file()
            and p.suffix not in (".partial", ".part", ".tmp", ".pyc")
            and not p.is_symlink()
        ):
            yield p


def inventory():
    items = set()
    for base in (BASE, CONF, LOG):
        items.update(files_in(base))
    for name in [
        "Run-Chapter1.ps1",
        "Resume-Chapter1.ps1",
        "Reproduce-Chapter1.ps1",
        "STATUS.md",
        "REPRODUCE-Chapter1.md",
    ]:
        items.add(ROOT / name)
    for names in ("tests/test_ch1*.py", "docs/Chapter1*.md"):
        items.update(ROOT.glob(names))
    original = read(LOG / "baseline.json")
    for f in items:
        assert f.exists() and f.resolve().is_relative_to(ROOT)
        assert f.relative_to(ROOT).as_posix() not in original
        if f.suffix == ".py":
            ast.parse(f.read_text(encoding="utf8"))
        assert f.suffix.lower() not in (".exe", ".dll", ".so", ".pyd", ".dat", ".bak", ".pem")
    return items


def official():
    regs = []
    for p in sorted(ORDER.glob("*.json")):
        q = read(p)
        n = q["name"]
        db = getdata(n)
        assert db["lock"] == sha(p)
        verify(q["files"])
        verify(q["dependencies"])
        for i, (t, rule) in enumerate(zip(db["trials"], q["plan"], strict=True)):
            assert i == t["id"] and all(t[k] == v for k, v in rule.items())
            if t.get("sha256"):
                assert t["sha256"] == fingerprint(batch(n) / t["file"])
        if q["kind"] in ("gate", "chapter-dev", "boss-dev", "chapter-eval"):
            regs.append(n)
    return regs


def review_members(official_names):
    files = {
        LOG / "TASK.md",
        LOG / "baseline.json",
        BASE / "independent.py",
        BASE / "independent_chapter.py",
        BASE / "witness.py",
        BASE / "impact_view.py",
        BASE / "outledger.py",
        BASE / "frames.py",
        BASE / "invoice.py",
        BASE / "verify_delivery.py",
        ROOT / "REPRODUCE-Chapter1.md",
        ROOT / "Resume-Chapter1.ps1",
        LOG / "diagnosis" / "chap14" / "launch.json",
    }
    for p in (LOG / "champions", LOG / "diagnosis/chap16/first"):
        if p.is_dir():
            files.update(files_in(p))
    for n in official_names:
        p = lockfile(n)
        q = read(p)
        files.add(p)
        files.update(ROOT / k for k in q["files"])
        files.update(files_in(batch(n)))
        files.update(files_in(LOG / "results" / n))
        if (LOG / "outgoing" / n).is_dir():
            files.update(files_in(LOG / "outgoing" / n))
        if (LOG / "comparison" / n).is_dir():
            files.update(files_in(LOG / "comparison" / n))
        for k in ("selected_by", "prior_gate", "first_run"):
            if q.get(k):
                linked = q[k]
                files.add(lockfile(linked))
                files.update(files_in(LOG / "results" / linked))
    return files


def bundle(items, archive, about, extras=()):
    assert not archive.exists()
    files = sorted(items)
    printed = []
    tmp = archive.with_suffix(".working")
    with zipfile.ZipFile(
        tmp, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=3, allowZip64=True
    ) as z:
        for p in files:
            name = "SkulGym/" + p.relative_to(ROOT).as_posix()
            method = (
                zipfile.ZIP_STORED
                if p.suffix in (".gz", ".zip", ".pt", ".npz")
                else zipfile.ZIP_DEFLATED
            )
            printed.append(fingerprint(p) + "  " + name)
            z.write(p, name, compress_type=method)
        for p in extras:
            assert p.is_file() and p.parent == ROOT.parent and p.suffix in (".html", ".zip")
            assert p.name not in z.namelist()
            printed.append(fingerprint(p) + "  " + p.name)
            z.write(
                p,
                p.name,
                compress_type=zipfile.ZIP_STORED if p.suffix == ".zip" else zipfile.ZIP_DEFLATED,
            )
        z.writestr("INVENTORY.sha256", "\n".join(printed) + "\n")
        z.writestr("README.md", about)
    with zipfile.ZipFile(tmp) as z:
        assert len(z.namelist()) == len(files) + len(extras) + 2
        for line in z.read("INVENTORY.sha256").decode().splitlines():
            h, rel = line.split("  ", 1)
            with z.open(rel) as stream:
                assert hashlib.file_digest(stream, "sha256").hexdigest() == h
    tmp.replace(archive)
    print(
        "Verified",
        len(files) + len(extras),
        "members",
        archive.name,
        archive.stat().st_size,
        fingerprint(archive),
        flush=True,
    )


def make(tag):
    files = inventory()
    names = official()
    review = review_members(names)
    meta = read(LOG / "delivery.json")
    assert tag == "Chapter1-" + meta["tag"]
    for p in [LOG / "cohorts" / "final", LOG / "integrity" / "final", LOG / "closures"]:
        review.update(files_in(p))
    review.update([LOG / "delivery.json", LOG / "acceptance.csv"])
    for n in meta["sets"]:
        review.update(files_in(LOG / "exchanges" / n))
    for slug in ["best", "chronicle", "final", "final01-net", "repaired17"]:
        review.update({LOG / "replay" / (slug + ".html"), LOG / "replay" / (slug + ".json")})
    assert review <= files
    extras = tuple(
        {
            ROOT.parent / ("SkulGym-" + tag + ".html"),
            ROOT.parent / meta["model"],
            ROOT.parent / "SkulAgent-Chapter1-FirstWin.zip",
        }
    )
    assert sha(ROOT.parent / meta["model"]) == meta["model_sha"]
    delta = ROOT.parent / ("SkulGym-" + tag + "-Delta.zip")
    check = ROOT.parent / ("SkulGym-" + tag + "-Audit.zip")
    chamber = [v for v in names if read(lockfile(v))["kind"] == "gate"]
    chapter = [v for v in names if v not in chamber]
    bundle(
        files,
        delta,
        "# 增量工程\n\n将 SkulGym-0.5.6-experiment.zip 解压到新文件夹，再把本包解压到同一文件夹，与其中的 SkulGym 目录合并。基线 SHA256 为 "
        + ORIGINAL
        + "。本包没有覆盖原始基线文件，报告与独立推理包已放在压缩包顶层。请进入 SkulGym 读取 REPRODUCE-Chapter1.md。\n",
        extras=sorted(extras),
    )
    notes = "# 独立复核\n\n压缩包内为完整正式分配的原始观察、干预、终态、预登记和逐局结果。独立计分仅依赖 Python 标准库，不运行游戏或策略。解压后进入 SkulGym 目录执行以下命令。\n\n"
    notes += "\n从审核包里解压后，在 SkulGym 目录用一条命令核验正式开局和全部通关证据。\n\n    python -ISB calibration/ch1/verify_delivery.py --all-gates\n\n也可以传入 --root 和审核 ZIP 的实际路径，额外检查包内逐文件摘要。下面是分项复算命令。\n\n"
    if chamber:
        notes += "    python -ISB calibration/ch1/independent.py --runs " + " ".join(chamber) + "\n"
    if chapter:
        notes += (
            "    python -ISB calibration/ch1/independent_chapter.py --runs "
            + " ".join(chapter)
            + "\n"
        )
    corrected = [n for n in chapter if (LOG / "outgoing" / n / "corrections.json").exists()]
    if corrected:
        notes += (
            "\n先按目标和事件顺序重算经去重的输出。旧明细和原始成绩保留。\n\n    python -ISB calibration/ch1/outledger.py --runs "
            + " ".join(corrected)
            + "\n"
        )
    passed = [
        name for name in chapter if read(LOG / "results" / name / "chapter-proof.json")["full"]
    ]
    if passed:
        notes += (
            "\n逐个核对过关局的树人终结、开箱、离场、下一章实际按键与末帧停止。\n\n    python -ISB calibration/ch1/witness.py --runs "
            + " ".join(passed)
            + "\n"
        )
        notes += (
            "\n核对交易按键、物品名与金额。保留原计分，不使用补充凭据追认胜局。\n\n    python -ISB calibration/ch1/invoice.py --runs "
            + " ".join(passed)
            + "\n"
        )
    notes += "\n定位死亡回执与第一章消失前后的样本，帧号沿用回放中的响应帧。\n\n    python -ISB calibration/ch1/frames.py chap16 2 27492 --radius 4\n\n如需重新推理，请使用基线加增量工程和对应依赖。\n"
    bundle(review, check, notes)
    return delta, check


def extracted(tag, folder):
    dest = WORK / folder
    dest.mkdir(parents=True, exist_ok=False)
    base = ROOT.parent / "SkulGym-0.5.6-experiment.zip"
    assert fingerprint(base) == ORIGINAL
    used = set()
    for name in (base, ROOT.parent / ("SkulGym-" + tag + "-Delta.zip")):
        with zipfile.ZipFile(name) as z:
            for s in z.namelist():
                assert s not in used and (dest / s).resolve().is_relative_to(dest.resolve())
                used.add(s)
            z.extractall(dest)
    print("Verified disjoint extraction", len(used), dest, flush=True)


if __name__ == "__main__":
    if sys.argv[1] == "build":
        make(sys.argv[2])
    elif sys.argv[1] == "extract":
        extracted(*sys.argv[2:])
    else:
        raise ValueError(sys.argv[1])
