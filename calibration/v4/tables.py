"""Explicit denominators for the autonomous benchmark and counterfactuals."""

from audit import csvsave
from design import OUT, write
from judge import read, summarize

NAMES = {
    "ppo": "第二代 PPO",
    "guard": "主动防御规则",
    "distance": "距离规则",
    "v1": "第一代 PPO",
    "no_dash": "禁冲刺",
    "no_cue": "遮挡前摇",
}
EXAMS = {"A": "A · 自由战斗", "ready": "B1 · 已有前摇", "fresh": "B2 · 首击后反击"}
METRICS = (
    "kill",
    "clean",
    "attacked",
    "active_evade",
    "counter",
    "clean_counter",
    "full",
    "chain_any",
)


def table(out, trials):
    sim = read(out / "simulation.json")
    order = read(OUT / "order.json")
    assert len(trials) == len(sim) == len(order)
    allrows = {}
    pairs = []
    by = []
    compared = []
    details = []
    for origin, data in (("live", trials), ("sim", sim)):
        for exam in EXAMS:
            for policy in NAMES:
                subset = [r for r in data if r["exam"] == exam and r["policy"] == policy]
                summaries = [r["summary"] for r in subset]
                agg = summarize(summaries)
                agg.update(
                    timeout=agg["status"].get("timeout", 0),
                    technical=sum(
                        agg["status"].get(k, 0)
                        for k in ("technical", "aborted", "invalid_binding", "unconfirmed")
                    ),
                )
                allrows[origin, exam, policy] = agg
                for case in sorted({r["name"] for r in subset}):
                    stats = [r["summary"] for r in subset if r["name"] == case]
                    assert len(stats) == 3
                    g = summarize(stats)
                    by.append(
                        dict(
                            domain=origin,
                            exam=exam,
                            policy=policy,
                            case=case,
                            **{k: v for k, v in g.items() if k != "status"},
                            timeout=g["status"].get("timeout", 0),
                        )
                    )
    gaps = []
    for exam in EXAMS:
        for name in NAMES:
            a, b = allrows["live", exam, name], allrows["sim", exam, name]
            for k in (
                "kill",
                "clean",
                "attacked",
                "no_cast_clean",
                "active_evade",
                "counter",
                "clean_counter",
                "full",
                "chain_any",
                "timeout",
                "technical",
                "opportunities",
                "contacts",
                "confirmed",
                "loss",
                "median_kill",
            ):
                den = "active_evade" if k == "counter" else "kill" if k == "median_kill" else "n"
                unit = (
                    "frames"
                    if k == "median_kill"
                    else "count/episode"
                    if k in ("opportunities", "contacts", "confirmed", "loss")
                    else "proportion"
                )

                def value(v, key=k, denominator=den):
                    if not v[denominator]:
                        return None
                    return v[key] if key == "median_kill" else v[key] / v[denominator]

                x, y = value(a), value(b)
                gaps.append(
                    dict(
                        exam=exam,
                        policy=name,
                        metric=k,
                        unit=unit,
                        live=a[k],
                        live_n=a[den],
                        sim=b[k],
                        sim_n=b[den],
                        live_value=x,
                        sim_value=y,
                        delta_live_minus_sim=x - y if None not in (x, y) else None,
                    )
                )
    csvsave(out / "metrics.csv", gaps)
    for t, s in zip(trials, sim, strict=True):
        assert t["id"] == s["id"] and t["policy"] == s["policy"]
        live = t["summary"]
        pred = s["summary"]
        dt = live["kill_frame"] - pred["kill_frame"] if live["kill"] and pred["kill"] else None
        base = {k: t[k] for k in ("id", "policy", "name", "exam", "rep")}
        compared.append(
            base
            | dict(
                kill_dt=dt,
                slot_live=t.get("slot"),
                slot_sim=s["slot"],
                **{
                    source + "_" + k: x[k]
                    for x, source in ((live, "live"), (pred, "sim"))
                    for k in (*METRICS, "loss", "status", "kill_frame")
                },
            )
        )
        details.append(
            base
            | {k: v for k, v in live.items() if not isinstance(v, list)}
            | dict(file=t["file"], target=t.get("target"), other=t.get("second"))
        )
    for exam in EXAMS:
        ppo = [t for t in trials if t["exam"] == exam and t["policy"] == "ppo"]
        for name in NAMES:
            for metric in ("clean", "active_evade", "clean_counter", "full", "chain_any"):
                wins = losses = ties = 0
                for t in ppo:
                    peer = next(
                        r
                        for r in trials
                        if r["policy"] == name and t["name"] == r["name"] and t["rep"] == r["rep"]
                    )
                    a = t["summary"][metric]
                    b = peer["summary"][metric]
                    wins += a > b
                    losses += a < b
                    ties += a == b
                pairs.append(
                    dict(
                        exam=exam,
                        peer=name,
                        metric=metric,
                        wins=wins,
                        ties=ties,
                        losses=losses,
                        n=len(ppo),
                    )
                )
    csvsave(out / "paired.csv", pairs)
    csvsave(out / "conditions.csv", by)
    csvsave(out / "sim-vs-live.csv", compared)
    csvsave(out / "episodes.csv", details)
    write(out / "summary.json", {"/".join(k): v for k, v in allrows.items()})
    bad = [
        t
        for t in trials
        if not t["summary"]["clean"]
        or (t["exam"] == "fresh" and not t["summary"]["full"])
        or (t["exam"] == "ready" and not t["summary"]["clean_counter"])
    ]
    write(out / "failures.json", bad)
    cf = read(out / "counterfactuals.json")
    cf_summary = {}
    for name in ("ppo", "guard"):
        for ex in EXAMS:
            arms = [p for p in cf if p["policy"] == name and p["confirmed"] and p["exam"] == ex]
            diff = [p["without"]["harm"] - p["original"]["harm"] for p in arms]
            cf_summary[name + "/" + ex] = dict(
                n=len(diff),
                increased=sum(v > 0 for v in diff),
                unchanged=sum(v == 0 for v in diff),
                decreased=sum(v < 0 for v in diff),
                sum_extra_damage=sum(diff),
            )
    write(out / "branch-summary.json", cf_summary)
    md = [
        "# V4 · 独立真机与模拟评测",
        "",
        "252 个预分配回合。按 14 个不同起点、每起点 6 种策略、每种 3 次交错执行。表内数字保留技术失败和非接触回合。重复采样用于检查稳定性，不能当作独立地图。",
        "",
        "[可视化逐帧记录](replay.html) · [回合表](episodes.csv) · [按起点](conditions.csv) · [逐对胜负](paired.csv) · [模拟与真机](sim-vs-live.csv) · [未达标记录](failures.json)",
        "",
    ]
    for ex, heading in EXAMS.items():
        md.extend(
            [
                f"## {heading}",
                "",
                "真实结算接触且零扣血、当帧回避标志为真、之前有可见前摇与冲刺，并与同一攻击者、同一动作实例的判定对应，才计确认回避。回击必须在回避后重新扣除指定目标生命。严格链要求首击后新出现的前摇来自指定目标。跨来源链允许另一棵树精反击。",
                "",
                "| 策略 | 击杀 | 无伤 | 有敌方判定 | 无判定 | 确认回避局 | 回避后命中 / 已回避 | 回击且无伤击杀 | 严格链 | 跨来源允许 | 累计承伤 | 击杀帧中位数 | 超时 / 技术异常 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for name, zh in NAMES.items():
            a = allrows["live", ex, name]
            n = a["n"]

            def fmt(x, a=a, n=n):
                return f"{a[x]}/{n}"

            counter = f"{a['counter']}/{a['active_evade']}" if a["active_evade"] else "—"
            md.append(
                f"| {zh} | {fmt('kill')} | {fmt('clean')} | {fmt('attacked')} | {n - a['attacked']}/{n} | {fmt('active_evade')} | {counter} | {fmt('clean_counter')} | {fmt('full')} | {fmt('chain_any')} | {a['loss']:g} | {a['median_kill']} | {a['timeout']} / {a['technical']} |"
            )
        md.extend(
            [
                "",
                "| 策略 | 真机判定 / 接触 / 确认回避次数 | 打断局 | 走位未接触局 | 冲刺未接触局 | 无出招无伤局 | 其他免伤 / 未决局 | 模拟无伤 | 真机差值 pp | 模拟回击无伤 | 差值 pp | 模拟严格链 | 差值 pp |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for name, zh in NAMES.items():
            a, b = allrows["live", ex, name], allrows["sim", ex, name]
            n = a["n"]
            cols = " | ".join(
                f"{b[k]}/{n} | {(a[k] - b[k]) * 100 / n:+.1f}"
                for k in ("clean", "clean_counter", "full")
            )
            md.append(
                f"| {zh} | {a['opportunities']} / {a['contacts']} / {a['confirmed']} | {a['interrupts']} | {a['walking']} | {a['displaced']} | {a['no_cast_clean']} | {a['other_immunity']} / {a['unresolved']} | {cols} |"
            )
        md.extend(
            [
                "",
                "打断、位移和其他免伤是可重叠的描述性标签。走位包含普通移动后未接触，不能单凭这些事件断言因果。已有前摇回合不把准备期的命中抵充计分后的首击。",
                "",
            ]
        )
    md.extend(
        [
            "## 移除单次冲刺的配对重演",
            "",
            "在模拟器中锁定同一个动作前快照与随机状态，只移除一次冲刺按下，原方向保留。两分支沿用同一后续命令至 24 个物理帧或原回合终点，较早终止分支停止。此表统计原分支已确认回避的动作，不替代真机证据。",
            "",
            "| 策略 | 考试 | 分支对 | 移除后承伤更多 | 相同 | 更少 | 总差值 |",
            "|---|---|---:|---:|---:|---:|---:|",
        ]
    )
    for label, item in cf_summary.items():
        policy, exam = label.split("/")
        md.append(
            f"| {NAMES[policy]} | {EXAMS[exam]} | {item['n']} | {item['increased']} | {item['unchanged']} | {item['decreased']} | {item['sum_extra_damage']} |"
        )
    md.extend(
        [
            "",
            "[所有分支](counterfactuals.json) · [原始会话与退出核验](sessions.json) · [每帧完整事件索引](events.csv.gz) · [原始文件 SHA-256](raw-index.csv) · [实机在线推理复核](integrity.json)",
            "",
        ]
    )
    md.extend(
        [
            "[所有指标分母与两端差值](metrics.csv) · [链条逐局归因](paths.csv) · [首次分歧](discrepancies.csv) · [边界实测](dash.csv) · [训练日志合表](training.csv)",
            "",
        ]
    )
    (out / "RESULTS.md").write_text("\n".join(md), encoding="utf8")
    return allrows
