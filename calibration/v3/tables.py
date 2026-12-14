"""Derived reports. All rows retain the denominator and the protocol used."""

from data import OUT, read, write
from eval_combat import reduce


def build(out):
    rows = read(out / "events.json")
    table = {}
    lines = [
        "# 战斗事件分层表",
        "",
        "事件按 ±2 帧窗口匹配。每个单元格为匹配 / 漏判 / 误判 / 实际数。命中和落空的片段列只纳入确实有普攻判定或投射物发射的片段，并按是否有对敌扣血分类。前两列的分母是片段数，后续事件列的分母是事件数。空场不含敌人。",
        "",
    ]
    for split, caption in (("blind", "盲测"), ("holdout", "留出"), ("fit", "开发")):
        lines.extend(
            [
                f"## {caption}",
                "",
                "| 来源及条件 | 有判定或发射 | 命中一致 / 落空一致 / 漏 / 误 | 对敌扣血 | 受击 | 闪避 | 掩码正确 / 请求 |",
                "|---|---:|---|---|---|---|---:|",
            ]
        )
        for profile, name in (
            ("entry", "空场"),
            ("targets", "外供靶框"),
            ("ent", "自然树精房"),
            ("archer", "自然弓手房"),
        ):

            def choose(r, p=profile, split=split):
                return r["profile"] == p and r["split"] == split

            source = [r for r in rows if choose(r)]
            for move, title in (
                ("", "全部"),
                ("AttackA", "地面 A"),
                ("AttackB", "地面 B"),
                ("JumpAttack", "空中普攻"),
                ("Skill", "头骨投掷"),
                ("Skill_Reborn", "回收"),
            ):
                selected = [
                    r
                    for r in source
                    if not move or move in [v[1] for v in r["labels"]["real"].get("start", [])]
                ]
                if not selected:
                    continue
                r = reduce(selected)
                table[f"{split}/{profile}/{move or 'all'}"] = r
                contacts = [
                    t
                    for t in selected
                    if t["labels"]["real"].get("cast") or t["labels"]["real"].get("fire")
                ]
                m = reduce(contacts)["binary"]["hit"] if contacts else None
                impact = " / ".join(str(m[k]) for k in ("tp", "tn", "fn", "fp")) if m else "—"
                f = []
                for label in ("hit", "hurt", "evade"):
                    c = r["events"][label]
                    f.append(
                        " / ".join(str(c[k]) for k in ("tp", "fn", "fp", "n"))
                        if profile != "targets" or label == "hit"
                        else "—"
                    )
                mask = r["events"]["mask"]
                lines.append(
                    f"| {name} · {title} | {len(contacts)} | {impact} | "
                    + " | ".join(f)
                    + f" | {mask['tp'] + mask['tn']} / {mask['n']} |"
                )
        lines.append("")
    lines.extend(
        [
            "各动作子集由真机动作实例选出，包含该动作的整条片段，因此同一轨迹可能进入多个子集，不应相加。用于判断拒绝、无响应或漏启动时请看[全体输入的评分](VALIDATION.md)与 [events.json](events.json)。完整计时和误差分层见 [strata.json](strata.json)。",
            "",
        ]
    )
    write(out / "strata.json", table)
    (out / "STRATA.md").write_text("\n".join(lines), encoding="utf8")


def bench():
    lines = [
        "# 4096 行 CUDA 同机复测",
        "",
        "对齐 4 帧重复上限，同一输入种子与批量。耗时为一次批量推进的摊销平均。显存为 PyTorch 活跃分配相对基线增量，测试峰值含预生成动作、分数、观察窗口、输出与测量缓冲。",
        "",
        "| 版本 | 模式 | 决策步/秒 | 物理帧/秒 | 墙钟 μs | Event μs | 环境 MiB | 峰值 MiB |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    modes = {
        "owned": "独立返回值",
        "reuse": "复用返回值",
        "legal": "合法动作 15",
        "shared": "合法 15 + 共享观测",
        "full96": "合法动作 96",
    }
    for v in (2, 3):
        for r in read(OUT / f"bench-v{v}.json")["samples"]:
            samples = r["samples"]
            time = sum(x["seconds"] for x in samples)
            assert r["decisions_s"] == round(sum(s["calls"] for s in samples) * 4096 / time)
            assert r["physical_s"] == round(sum(s["ticks"] for s in samples) / time)
            lines.append(
                f"| V{v} | {modes[r['mode']]} | {r['decisions_s']:,} | {r['physical_s']:,} | {r['batch_us']} | {r['events_us']} | {r['env_mib']} | {r['peak_mib']} |"
            )
    lines.extend(
        [
            "",
            "CUDA 区间前后同步，另记同流 Event。预热 2 × 256 次，再测 3 × 4096 次。物理帧取累计计数差。默认与复用两项读取相同 int64 动作表。合法动作使用相同预生成分数，对两版共同的前 15 个动作各自筛选，并另列 V3 全部 96 个动作。共享观测附加同一份修正后的 6 通道转换、掩码和历史更新。没有网络推理、反传、PPO 或客户端。",
            "",
            "V2 使用归档的校准运动战斗场，V3 使用双目标训练场。布局、分支、战斗规则和合法动作集合有变化，两个任务的计算量不同。不能把差异全部归因于一个内核优化。共享转换路径有较多小型 Torch 操作，后续适合用独立的融合内核复核。",
            "",
            "[V2 三轮记录](bench-v2.json) · [V3 三轮记录](bench-v3.json)",
            "",
        ]
    )
    (OUT / "BENCHMARK.md").write_text("\n".join(lines), encoding="utf8")


if __name__ == "__main__":
    build(OUT / "final")
    bench()
