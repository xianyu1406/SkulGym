"""Readable tables generated from all assigned outcomes."""

from common51 import OUT, read, csvread
from tables51 import NAMES, EXAMS


def fmt(x):
    return "—" if x is None else f"{x:g}"


def report(folder):
    scores = read(folder / "summary.json")
    pairs = csvread(folder / "comparisons.csv")
    notes = [
        "# V5.1 全量结果表",
        "",
        "[双轨逐帧回放](replay.html) · [全部回合](episodes.csv) · [逐决策记录](decisions.csv.gz) · [切换事件](active-events.csv) · [每个起点](conditions.csv) · [全部配对](comparisons.csv) · [失败与异常](failure-index.csv)",
        "",
        "双杀与无伤保留准备失败的分母。有效接管指通过起始检查且无技术故障。用时只对双杀计，按 60 Hz 读取。最坏值是单局累计承伤峰值。防御规则是独立整套控制器。固定近端、固定远端、实时最近、低血量和威胁优先均使用同一冻结 V5 网络。",
        "",
    ]
    for group in ("blind", "pressure", "handover", "lead"):
        names = [p for p in NAMES if "live/" + group + "/" + p in scores and p != "idle"]
        if not names:
            continue
        names.sort(
            key=lambda k: 0 if k == "active" else 1 if k == "opening" else 3 if k == "guard" else 2
        )
        notes.extend(
            [
                "## " + EXAMS[group],
                "",
                "| 策略 | 双杀 / 分配 | 无伤 / 分配 | 无伤 / 有效 | 累计 / 最坏 HP | 中位 / P95 帧 | 空挥 / 判定 | 冲刺请求 / 启动 | 模拟无伤 | 真机差 pp |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for p in names:
            a, b = [scores[f"{d}/{group}/{p}"] for d in ("live", "sim")]
            notes.append(
                f"| {NAMES[p]} | {a['kill']}/{a['n']} | {a['clean']}/{a['n']} | {a['clean']}/{a['valid']} | {a['loss']:g} / {fmt(a['worst'])} | {fmt(a['median'])} / {fmt(a['p95'])} | {a['miss']}/{a['casts']} | {a['dash_requests']}/{a['dash_starts']} | {b['clean']}/{b['n']} | {100 * (a['clean_rate'] - b['clean_rate']):+.1f} |"
            )
        notes.extend(
            [
                "",
                "| 策略 | 开局选远 / 有效 | 主动 / 改键 | 未改键 | 快速回切 / 其中无效 | 死亡强制 | 同时命中 | 首杀后承伤 | 前摇中接战通过 / 机会 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for p in names:
            a = scores[f"live/{group}/{p}"]
            val = f"{a['pressure_success']}/{a['pressure_all']}" if a["pressure_all"] else "—"
            notes.append(
                f"| {NAMES[p]} | {a['first_far']}/{a['valid']} | {a['active']}/{a['changed']} | {a['unchanged']} | {a['rapid_return']}/{a['ineffective_return']} | {a['forced']} | {a['multi']} | {a['post_loss']:g} | {val} |"
            )
        notes += [
            "",
            "快速回切指上次主动换序后 12 帧内又主动换回。无效回切进一步要求首次切换没有改变按键，且到换回之前没有对任一绑定目标造成伤害。前摇中接战要求首杀时幸存者正在前摇，其后成功双杀且没有新增损失。零机会记为缺样。",
            "",
        ]
        if group in ("blind", "pressure"):
            notes.extend(
                [
                    "| 主动选敌对照 | 双方有效无伤 胜/平/负 | 更快 胜/平/负 | 按起点更快 胜/平/负 | 更少空挥 胜/平/负 |",
                    "|---|---:|---:|---:|---:|",
                ]
            )
            for p in names:
                if p == "active":
                    continue
                stats = []
                for metric, unit in (
                    ("valid_clean", "pairs"),
                    ("frames", "pairs"),
                    ("frames", "openings"),
                    ("miss", "pairs"),
                ):
                    row = next(
                        r
                        for r in pairs
                        if r["domain"] == "live"
                        and r["cohort"] == group
                        and r["peer"] == p
                        and r["metric"] == metric
                        and r["unit"] == unit
                    )
                    stats.append(f"{row['wins']}/{row['ties']}/{row['losses']}")
                notes.append("| " + NAMES[p] + " | " + " | ".join(stats) + " |")
            notes.append("")
    notes.extend(
        [
            "## 不行动的风险对照",
            "",
            "松开按键，观察至第一次受伤或 104 帧。这些回合不和战斗策略合并。",
            "",
            "| 对照来源 | 有效 / 分配 | 受伤 / 有效 | 累计损失 HP |",
            "|---|---:|---:|---:|",
        ]
    )
    for key in ("idle", "pressure", "handover"):
        s = scores.get("live/" + key + "/idle")
        if s:
            notes.append(
                f"| {EXAMS[key]} | {s['valid']}/{s['n']} | {s['hurt']}/{s['valid']} | {s['loss']:g} |"
            )
    notes += [
        "",
        "提前组与常规组按相同世界时刻截止，提前 16 帧内受伤也计入。所有配对使用相同的动作前缀和重复编号，真机无法保证两次随机流相同。按起点统计为各起点内配对差值求和后取符号。",
        "",
        "[模拟与真机差值](gaps.csv) · [实际风险对照](idle-pairs.csv) · [提前接管](lead.csv) · [首次分歧](first-gap.csv) · [单次选择干预](interventions.csv) · [一致性](agreement.csv) · [条件分层](groups.csv)",
    ]
    (folder / "RESULTS.md").write_text("\n".join(notes) + "\n", encoding="utf8", newline="\n")
