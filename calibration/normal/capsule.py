"""Local offline evidence archive. Includes all assigned trials in every
requested batch; the recording format is per-frame telemetry, not game assets.
"""

from basech import *
from normal_update import item
import argparse


def build(name, groups, extras):
    assert __debug__ and re.fullmatch("[a-z0-9-]+", name) and groups
    folder = LOG / "capsules"
    folder.mkdir(exist_ok=True)
    dest = folder / (name + ".zip")
    assert not dest.exists()
    archive = {}
    sets = []
    commands = []

    def add(p, digest=None):
        rel = p.relative_to(ROOT).as_posix()
        assert p.is_file() and p.resolve().is_relative_to(ROOT) and not p.is_symlink()
        digest0 = sha(p)
        assert not digest or digest0 == digest, rel
        archive[rel] = digest0

    def tree(p):
        if not p.is_dir():
            return
        for f in p.rglob("*"):
            if f.is_file() and "__pycache__" not in f.parts and f.suffix not in (".pyc", ".pyo"):
                add(f)

    for k in ("START-V56.md", "pyproject.toml", "reports-normal/N11-task.md"):
        add(ROOT / k)
    for k in (
        "independent",
        "audit",
        "proof",
        "check_capsule",
        "reconcile",
        "invoice",
        "swap_proof",
        "outledger",
        "control_replay",
        "hazard_receipts",
        "vital_changes",
        "arena_lab",
        "arena_report",
        "capsule",
        "normal_update",
        "campaign_stats",
        "basech",
    ):
        add(BASE / (k + ".py"))
    add(BASE / "progress_template.html")
    add(BASE / "arena_view.html")
    for label in groups:
        n, report = item(label)
        db = getdata(n)
        spec = read(lockfile(n))
        assert len(spec["plan"]) == len(db["trials"]) and n not in {q["name"] for q in sets}
        sets.append(dict(name=n, report=report, panel=spec["kind"], count=len(db["trials"])))
        add(lockfile(n), db["lock"])
        for k, h in {**spec["dependencies"], **spec["files"]}.items():
            add(ROOT / k, h)
        add(batch(n) / "session.json")
        add(LOG / "results" / n / (report + ".json"))
        for row in db["trials"]:
            if row["sha256"]:
                add(batch(n) / row["file"], row["sha256"])
            assert row["status"] != "active"
            check = LOG / "recomputed" / n / f"redact-{row['id']}.json"
            if check.exists():
                add(check)
                commands.append(f"python -B calibration/normal/control_replay.py {n} {row['id']}")
        tree(LOG / "results" / n)
    for key in extras:
        p = ROOT / key
        assert p.resolve().is_relative_to(LOG.resolve())
        if p.is_dir():
            tree(p)
        else:
            add(p)
    note = (
        """# 实机证据复算

保留完整批次及失败记录。只读复核可以使用 Python 3.11 及以上版本，在解压后的 SkulGym 根目录运行。不要开启 -O。无须启动客户端，不需要网络或第三方包。

```powershell
python -ISB calibration/normal/check_capsule.py . --output check-local.json
```

也可在已知可信的工程目录下，用相同工具直接读取压缩包，路径作为第一个参数。OFFLINE.json 内有声明的组、审计变体与全部原始文件的 SHA-256。每一组都验证正式存档保护、开局、操作与伤害回执。未达到胜利条件的局仍作为失败。仅核对哈希时用 --integrity-only，不能用作成绩复核。

## 附加的逐键重算

以下可选检查需要原工程使用的 CPU 推理依赖，如 NumPy。它运行封存的策略源码，请只使用可信的本机发布包。种子、地图标签和未开放路线不会传给重算控制器。不会向游戏发送输入。

```powershell
"""
        + "\n".join(commands)
        + "\n```\n"
    )
    needed = sum((ROOT / q).stat().st_size for q in archive)
    if shutil.disk_usage(folder).free < needed + 1_200_000_000:
        raise OSError("archive storage margin")
    header = dict(name=name, cohorts=sets, sha256=archive, created=now())
    with zipfile.ZipFile(
        dest, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=3, allowZip64=True
    ) as z:
        for rel in sorted(archive):
            z.write(
                ROOT / rel,
                "SkulGym/" + rel,
                compress_type=zipfile.ZIP_STORED
                if rel.endswith((".gz", ".npz"))
                else zipfile.ZIP_DEFLATED,
            )
        z.writestr("SkulGym/OFFLINE.json", json.dumps(header, ensure_ascii=False, indent=1))
        z.writestr("SkulGym/复算说明.md", note)
    h = sha(dest)
    with dest.with_suffix(".sha256").open("x") as f:
        f.write(h + "  " + dest.name + "\n")
    print("bundle", len(archive), dest.stat().st_size, h)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("name")
    p.add_argument("groups", nargs="+")
    p.add_argument("--also", nargs="*", default=[])
    a = p.parse_args()
    build(a.name, a.groups, a.also)
