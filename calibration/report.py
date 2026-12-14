"""Recalculate the archived proof and first divergences without Steam or C#."""

import argparse
import csv
import gzip
import hashlib
import json
from collections import Counter
from pathlib import Path

from records import DATA, ROOT, write

FIELDS = {
    "x": "水平位置",
    "y": "垂直位置",
    "jump_height": "最大跳高",
    "jump_start": "起跳帧",
    "landing_time": "落地帧",
    "landing_x": "落点 x",
    "dash_start": "冲刺开始帧",
    "dash_distance": "冲刺距离",
    "dash_end": "冲刺结束帧",
    "resume_time": "恢复移动帧",
}


def read(p):
    return json.loads(p.read_text(encoding="utf8"))


def dossier(out):
    summary = read(out / "summary.json")
    fit = read(out / "fit.json")
    frozen = read(DATA / "freeze.json")
    if fit["frozen_sha256"] != frozen["config"].lower():
        raise ValueError("parameters changed vs original blind freeze")
    first = read(DATA / "pre-replay-fix/summary.json")
    assert first["meta"]["rule_hash"] == frozen["rules"]
    with (
        gzip.open(out / "frames.csv.gz") as current,
        gzip.open(DATA / "pre-replay-fix/frames.csv.gz") as original,
    ):
        equal = current.read() == original.read()
    assert equal, "frame export differs from the pre-replay-fix results"
    hashes = read(DATA / "v1-sha256.json")
    for path, digest in hashes.items():
        if path.startswith(("reports/", "configs/")):
            assert hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == digest
    with gzip.open(ROOT / "calibration/live/sample.jsonl.gz", "rt", encoding="utf8") as f:
        old = [json.loads(line) for line in f][1:]
    enemy = [a for row in old for a in row["state"]["enemyMotions"]]
    audit = {
        "legacy": {
            "decisions": len(old),
            "frames": sum(r["frames"] for r in old),
            "dash": sum(r["action"][3] for r in old),
            "empty_motion": sum(not r["state"]["motion"] for r in old),
            "enemy_entries": len(enemy),
            "empty_enemy": enemy.count(""),
        },
        "pre_replay_fix_export_equal": equal,
        "sessions": [],
        "signals": {},
    }
    coverage = Counter()
    infinite = Counter()
    with (out / "index.csv").open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(
            [
                "session",
                "file",
                "name",
                "group",
                "rep",
                "seed",
                "map",
                "start_frame",
                "frames",
                "repeat4",
                "status",
                "sha256",
            ]
        )
        for folder in (
            "probe",
            "probe2",
            "raw",
            "blind",
            "contact-pilot",
            "contact",
            "contact-air",
        ):
            hit = folder.startswith("contact")
            m = read(DATA / folder / ("contact.json" if hit else "session.json"))
            check = ("matched", "save_unchanged", "bridge_removed", "game_exited", "isolated")
            if not all(m[k] for k in check):
                raise RuntimeError(f"failed save or process verification in {folder}")
            audit["sessions"].append(
                {
                    k: m[k]
                    for k in (
                        *check,
                        "save_files",
                        "start",
                        "stop",
                        "bridge",
                        "package",
                        "seed",
                        "version",
                    )
                }
                | {"folder": folder, "trials": len(m["trials"])}
            )
            if hit:
                continue
            for t in m["trials"]:
                spec = t["case"]
                path = DATA / folder / t["file"]
                assert hashlib.sha256(path.read_bytes()).hexdigest() == t["sha256"]
                with gzip.open(path, "rt", encoding="utf8") as stream:
                    frames = [json.loads(line) for line in stream]
                frames = [r for r in frames if r["kind"] == "frame"]
                w.writerow(
                    [
                        folder,
                        t["file"],
                        spec["name"],
                        spec.get("split", "probe"),
                        spec.get("rep", 0),
                        t["seed"],
                        t.get("map"),
                        t.get("start_frame"),
                        len(frames),
                        spec.get("repeat4", False),
                        t["status"],
                        t["sha256"],
                    ]
                )
                if folder in ("raw", "blind"):
                    for r in frames:
                        s = r["state"]
                        coverage["frames"] += 1
                        coverage["bind_one_before"] += s["bindFrame"] + 1 == s["unityFrame"]
                        coverage["applied_matches"] += s["held"] == r["requested"]
                        if s["hasMotion"]:
                            coverage["has_motion"] += 1
                        if s["actionType"] == "Dash":
                            coverage["has_dash_type"] += 1
                        infinite.update(r.get("nonfinite", {}).keys())
    audit["signals"] = {"counts": dict(coverage), "nonfinite": dict(infinite)}
    write(out / "audit.json", audit)
    events = read(out / "events.json")
    write(
        out / "failures.json",
        {
            "acquisition": [
                t for t in read(DATA / "probe/session.json")["trials"] if t["status"] == "failed"
            ],
            "first_pass": [
                {"file": r["file"], "first": r["v2"]["first"]}
                for r in read(DATA / "first-pass/events.json")
                if r["v2"]["first"]
            ],
            "final": [r for r in events if r["v2"]["first"]],
            "interference": summary["meta"]["issues"],
        },
    )
    lines = [
        "# 初始角色运动验证",
        "",
        "单位为游戏世界单位和 60 Hz 逻辑帧。位置按采样帧汇总，事件按实际匹配次数汇总。绝对误差越小越好。每条轨迹只对齐一次脚底起点。",
        "",
        "[逐帧交互图](trajectory.html) · [动作序列](air_chain.csv) · [所有事件](events.json) · [失败案例](failures.json) · [可观测性与存档](audit.json) · [试验索引](index.csv)",
        "",
    ]
    for group, title in (("holdout", "原留出组"), ("blind", "冻结后盲测"), ("fit", "拟合组")):
        rows = summary[group]
        lines.extend(
            [
                f"## {title} · {rows['v2']['n']} 条",
                "",
                "| 指标 | V1 样本 | V1 中位数 | V1 P95 | V1 最差 | V2 样本 | V2 中位数 | V2 P95 | V2 最差 | V2 最大值所在记录 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---|",
            ]
        )
        for key, name in FIELDS.items():
            v1 = rows["v1"]["errors"].get(key)
            v2 = rows["v2"]["errors"].get(key)
            if not v2:
                continue

            def segment(v):
                if v is None:
                    return "0 | — | — | —"
                return f"{v['n']} | {v['median']:.6f} | {v['p95']:.6f} | {v['max']:.6f}"

            worst = v2["worst"].split(".")[0] if v2["max"] else "全为零"
            lines.append(f"| {name} | {segment(v1)} | {segment(v2)} | {worst} |")
        lines.extend(
            [
                "",
                "| 事件 | 请求数 | 真机成功 / 无响应 | V1 成功 / 漏判 / 误判 | V2 成功 / 漏判 / 误判 |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for key, name in [
            ("jump", "跳跃"),
            ("dash", "冲刺"),
            ("recast", "再次冲刺"),
            ("resume", "冲刺后重新起步"),
        ]:
            c = rows["v2"]["events"]
            if key + "_attempts" not in c:
                continue
            attempts = c[key + "_attempts"]
            live = c[key + "_live"]

            def hits(groupdata, k=key):
                v = groupdata["events"]
                return f"{v[k + '_sim']} / {v[k + '_miss']} / {v[k + '_spurious']}"

            lines.append(
                f"| {name} | {attempts} | {live} / {attempts - live} | {hits(rows['v1'])} | {hits(rows['v2'])} |"
            )
            if key == "recast":
                repeat_rates = [
                    row["events"]["recast_sim"] / attempts for row in (rows["v1"], rows["v2"])
                ]
                lines.append(
                    f"| 再冲成功率 | {attempts} | {live / attempts:.2%} | {repeat_rates[0]:.2%} | {repeat_rates[1]:.2%} |"
                )
        lines.extend(
            [
                "",
                f"V2 有 {rows['v2']['divergent_trials']} 条触发分歧判定。落地漏判 / 多判分别为 V1 {rows['v1']['events']['land_miss']} / {rows['v1']['events']['land_spurious']}，V2 {rows['v2']['events']['land_miss']} / {rows['v2']['events']['land_spurious']}。",
                "",
            ]
        )
    lines.extend(
        [
            "## 复核说明",
            "",
            "真机响应按运行中的 Jump、Dash 类型判定，连冲用归一化进度重启区分。按下事件后的 4 帧内匹配，遇下一次同键按下立即截止，事件保留原始帧号。漏事件和误响应不计作零误差。连续按住只产生一次按下。再次冲刺包含同一条轨迹内第一次之后的所有冲刺按下，含有意在冷却中做的负例。",
            "",
            "冲刺结束为动作停止的第一个采样点或后续冲刺重启点，距离以动作开始前至有效动作最后一帧的水平位移绝对值计算。起步实验依据冲刺结束后有方向输入、且开始沿该方向移动的首帧。落点按各自首次重新接地的位置比较。跳高是整条有跳跃轨迹的最高相对位置。若无匹配不计算时差。",
            "",
            "首次分歧阈值为任一位置轴大于 0.002，或跳跃、冲刺起始、朝向、接地不一致。最终盲测的 left_turn_tap 三次均在第 25 帧出现朝向偏差，直到第 128 帧仍存在。保留样本供下阶段追踪。此处没有把验证结果反馈进拟合参数。",
            "",
            "这些统计覆盖固定场景和输入，不包含障碍、角色切换、装备、天赋、训练策略或跨版本泛化。P95 使用线性插值。重复试验使用相同输入与种子，不能将相关的帧当作独立随机样本。",
            "",
        ]
    )
    (out / "VALIDATION.md").write_text("\n".join(lines), encoding="utf8")
    print("verified archived outputs and exit checks", audit["signals"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=DATA)
    dossier(parser.parse_args().out)
