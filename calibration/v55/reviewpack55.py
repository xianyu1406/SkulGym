"""Create the optional small review archive using only recorded outcomes."""

from common55 import *
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
import shutil, subprocess, sys, tempfile


def main():
    dst = ROOT.parent / "SkulGym-V5.5-review.zip"
    reports = OUT / "results"
    files = [q for q in reports.glob("*.csv") if q.name != "decisions.csv"]
    files += [
        *OUT.glob("*-order.json"),
        *OUT.glob("*-lock.json"),
        OUT / "panels.json",
        OUT / "SkulGym-V5.4-room-audit.csv",
        OUT / "prior.csv",
        OUT / "prior-waves.csv",
        OUT / "terrain.csv",
        OUT / "takeoffs.csv",
        OUT / "graph.csv",
        CFG / "profiles.json",
        CFG / "cohorts.json",
        CFG / "exam.json",
    ]
    files += [
        OUT / "learning" / f for f in ("test.csv", "selection.json", "curve.csv", "throughput.csv")
    ]
    sample = {("D0", 2), ("D2", 1), ("D3", 0), ("K", 9), ("K1", 9), ("K1", 2)}
    eps = csvread(reports / "episodes.csv")
    rooms = csvread(reports / "rooms.csv")
    for phase in ("S1", "T1", "N", "L", "F"):
        rows = [q for q in rooms if q["phase"] == phase and q["level"] == "1"]
        for group_name, part in group(rows, "room" if phase in ("S1", "N", "F") else "result"):
            v = next((r for r in part if r["arm"] == "near"), part[0])
            sample.add((phase, int(v["id"])))
    for phase in ("T1", "L"):
        for k in ("second_engaged", "two"):
            v = next((q for q in eps if q["phase"] == phase and q[k] == "1"), None)
            if v:
                sample.add((phase, int(v["id"])))
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch) / "V55-review"
        root.mkdir()
        for file in files:
            assert not (root / file.name).exists()
            shutil.copyfile(file, root / file.name)
        shutil.copyfile(PKG / "independent55.py", root / "review.py")
        sd = root / "samples"
        sd.mkdir()
        for group_name, i in sorted(sample):
            t = trials(group_name)[i]
            shutil.copyfile(OUT / group_name / t["file"], sd / (group_name + "-" + t["file"]))
        (root / "README.md").write_text(
            """# SkulGym V5.5 独立复核

在本目录运行 python review.py。只需要 Python 标准库和开启断言的解释器。脚本独立加总逐事件损失，核对各组分配、成功、资源连续性、角色变化、奖励与时间。原始案例目录按实验批次和原文件名命名。这些案例用于复核关键环节。估计成功率使用完整分母。

如同目录的上级目录有完整工程压缩包，运行 python review.py --archive ../SkulGym-0.5.5-experiment.zip 可直接核验其中的全部实验原始证据。逐帧复现神经网络和控制器还需要完整工程的 Reproduce-V55.ps1。

K 为首次已知房回归，K1 为同分配完整复测，S1 与 T1 是首次实际留出单房和连续试验。旧 S 和 T 只注册而未进游戏。D 与 P 开头的组属于工程诊断。N、L、F 等后续批次，单独报告，同起点修复复测不得替换首次盲测。角色违规按失败处理。联合通过要求合规换房且确认奖励到账。头骨不作为装备机会。只在 after_last_valid 为 1 时读取 post_death_loss。
""",
            encoding="utf8",
        )
        write(
            root / "digest.json",
            {q.relative_to(root).as_posix(): sha(q) for q in root.rglob("*") if q.is_file()},
        )
        result = subprocess.check_output(
            [sys.executable, "-ISB", "review.py"], cwd=root, encoding="utf8"
        )
        (root / "review.txt").write_text(result, encoding="utf8")
        print(result[-350:])
        with ZipFile(dst, "w", compression=ZIP_DEFLATED, compresslevel=5) as z:
            for p in sorted(root.rglob("*")):
                if p.is_file():
                    z.write(
                        p,
                        "V55-review/" + p.relative_to(root).as_posix(),
                        compress_type=ZIP_STORED if p.suffix == ".gz" else ZIP_DEFLATED,
                    )
    with ZipFile(dst) as z:
        assert z.testzip() is None
    print(len(sample), "samples", dst.name, dst.stat().st_size, sha(dst))


if __name__ == "__main__":
    main()
