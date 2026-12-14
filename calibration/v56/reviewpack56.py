from common56 import *
import tempfile, shutil, subprocess, zipfile


def build():
    original = OUT / "history"
    result = OUT / "results"
    target = ROOT.parent / "SkulGym-V5.6-review.zip"
    with tempfile.TemporaryDirectory(dir=ROOT.parent) as tmp:
        base = Path(tmp) / "V56-review"
        raw = base / "samples"
        raw.mkdir(parents=True)
        for folder, names in [
            (
                original,
                "amended-runs amended-rooms leaderboard adjustments forecast patterns unbound leads first-cues tails dash-summary",
            ),
            (
                result,
                "episodes overall rooms paired factorial contrasts failures transfer online-forecast alerts redistribution connections landings56 coverage exposure detours returns predictions first-divergence follow90 execution health-events hp-increase",
            ),
            (OUT, "local counterfactuals"),
        ]:
            for name in names.split():
                p = folder / (name + ".csv")
                if p.exists():
                    shutil.copy2(p, base / p.name)
        for p in [
            *OUT.glob("*-order.json"),
            *OUT.glob("*-lock.json"),
            *CFG.glob("*.json"),
            OUT / "SkulGym-V5.6-Prompt.md",
        ]:
            shutil.copy2(p, base / p.name)
        old = [("S1", 4), ("S1", 38), ("F", 5), ("F", 8), ("F", 0), ("F", 2)]
        for group_no, i in old:
            path = V55 / group_no / f"{i:04d}.jsonl.gz"
            shutil.copy2(path, raw / ("old-" + group_no + "-" + path.name))
        wanted = {("pilot", 0), ("pilot", 5), ("pilot", 13), ("dev", 26)}
        eps = csvread(result / "episodes.csv")
        from play56 import examples

        wanted.update(examples(result))
        for phase in ["blind", "safety", "testseen", "regress", "chain", "novelchain", "strict"]:
            part = [v for v in eps if v["phase"] == phase]
            if phase in ("chain", "novelchain"):
                for label in ("0", "1"):
                    first = next((v for v in part if v["success"] == label), None)
                    if first:
                        wanted.update(
                            (phase, int(v["id"])) for v in part if v["seed"] == first["seed"]
                        )
            else:
                different = next(
                    (
                        v
                        for v in csvread(result / "paired.csv")
                        if v["phase"] == phase and v["before"] != v["after"]
                    ),
                    None,
                )
                target_seed = different["seed"] if different else part[0]["seed"]
                wanted.update((phase, int(v["id"])) for v in part if v["seed"] == target_seed)
        for ph, i in sorted(wanted):
            path = OUT / ph / f"{i:04d}.jsonl.gz"
            shutil.copy2(path, raw / ("new-" + ph + "-" + path.name))
        shutil.copy2(PKG / "independent56.py", base / "review.py")
        (base / "README.md").write_text(
            """# SkulGym V5.6 独立复核

在此目录运行 python review.py，标准库即可。脚本复算全部新实验分配的评分汇总，并从抽样轨迹重新计算玩家 HP 序列、护盾、溢出、同源重复伤害及真实换房证据。samples 只用于过程核对，不是成功率分母。

可将完整压缩包放在上级目录并运行 python review.py --archive ../SkulGym-0.5.6-experiment.zip，直接复算其中 207 局 V5.5 原始记录和 162 局 V5.6 记录。模型和控制器的逐帧再推理另见完整工程的 Reproduce-V56.ps1。

A 为旧基线，B 只改路线，C 只改风险干预，D 合并。pilot 是工程迭代，dev 用于选模。blind、testseen、regress、chain、novelchain、safety 分开报告。表中 paired 的差值方向为候选减基线。旧账本修正版在 amended-runs.csv 和 amended-rooms.csv。旧预测法的点位和支撑面均为事后诊断，不能直接解释为避免的 HP。
""",
            encoding="utf8",
        )
        write(
            base / "digest.json",
            {p.relative_to(base).as_posix(): sha(p) for p in base.rglob("*") if p.is_file()},
        )
        validation = subprocess.check_output(
            [sys.executable, "-ISB", "review.py"], cwd=base, encoding="utf8"
        )
        (base / "review.txt").write_text(validation, encoding="utf8")
        print(validation[-450:])
        with zipfile.ZipFile(target, "w", compression=8, compresslevel=6) as z:
            for f in sorted(base.rglob("*")):
                if f.is_file():
                    z.write(
                        f,
                        "V56-review/" + f.relative_to(base).as_posix(),
                        compress_type=0 if f.suffix == ".gz" else 8,
                    )
    with zipfile.ZipFile(target) as z:
        assert z.testzip() is None
    print("examples", len(old) + len(wanted), target.stat().st_size, sha(target))


if __name__ == "__main__":
    build()
