"""Stage-specific aggregates with no cross-cohort pooling and no retakes."""

from collections import Counter
import numpy as np
from common511 import OUT, CFG, read, write, csvout, csvread
from tables51 import record, stats, pct
from score51 import next_damage

NAMES = dict(
    active="冻结主动",
    hold_active="同权重开局锁定",
    key_gate="同键保持",
    near="固定近端",
    nearest_live="实时最近",
    opening="独立开局网络",
    target_ft="仅高层微调",
    defence="仅走位纠错",
)
TITLES = dict(
    timing="旧压力接管对照",
    pressure="新压力盲测",
    continuous="早期连续作战",
    handover="首杀接战专项",
)
METRICS = (
    "kill",
    "clean",
    "loss",
    "frames",
    "miss",
    "dash_requests",
    "rejected",
    "active",
    "rapid_return",
    "post_loss",
    "aligned_end",
)


def features(t, r, domain, phase):
    a = record(t, r, domain, phase)
    f = r.get("frames", [])
    d = r.get("decisions", [])
    if r:
        for i, actor in enumerate(r["initial"]["actors"]):
            a[f"actor{i}_dx"] = actor["x"] - r["initial"]["x"]
    denial = []
    delay = []
    moving = 0
    nearby = 0
    submitted = 0
    for c in d:
        if c["obs"][72] > 0:
            nearby += 1
            moving += int(c["code"] in (1, 2))
        j = c["t"]
        span = f[j : j + 4]
        if c["code"] in (6, 7, 8):
            if not any(s["dash"] for s in span):
                denial.append((j, c["obs"][72] > 0))
            submitted += 1
        if c["code"] >= 9 and not any(q["began"] in (1, 2) for q in span):
            if any(q["began"] in (1, 2) for q in f[j + 4 : j + 16]):
                delay.append(j)
    first = a["first"]
    window = []
    threat = 0
    source = None
    attack = None
    future = []
    self_hurt = 0
    cast_tick = None
    if first and a["survivor_wind"]:
        tick = f[first - 1]
        survivor = 1 if tick["kills"] == 1 else 0
        e = tick["actors"][survivor]
        source = e["id"]
        attack = e["seq"]
        for k, frame in enumerate(f[first:], first + 1):
            if any(tuple(pair) == (source, attack) for pair in frame["enemy_casts"]):
                threat = 1
                cast_tick = k
            for q in frame["contacts"]:
                if q[0] == source and q[1] == attack:
                    future.append(q)
                    self_hurt += q[2]
    return a | dict(
        nodata=not bool(f),
        actual_lead_loss=sum(q["loss"] for q in f[: t["lead"]]),
        veto=sum(bool(c.get("veto")) for c in d),
        proposed=sum(bool(c.get("proposed")) and c["t"] > 0 for c in d),
        rejected=len(denial),
        cd_rejected=sum(cd for _, cd in denial),
        late_onset_candidates=len(delay),
        move_in_cd=moving,
        cd_decisions=nearby,
        override=sum(bool(c.get("override")) for c in d),
        opportunity=int(bool(a["survivor_wind"])),
        opportunity_hurt=int(bool(a["survivor_wind"]) and a["post_loss"] > 0),
        threat_source=source,
        instance=attack,
        survivor_cast=threat,
        cast_tick=cast_tick,
        contact=int(bool(future)),
        evade_contact=int(any(z[3] and not z[2] for z in future)),
        survivor_hit=int(bool(self_hurt)),
        source_loss=self_hurt,
        alive_overlap=bool(a["survivor_wind"] and a["kill"] and not a["post_loss"]),
        same_instance_pass=bool(threat and not a["post_loss"] and a["kill"]),
        nominal_deadline=t["limit"] - t["lead"],
    )


def metrics(q):
    result = stats(q)
    valid = [t for t in q if not t["technical"]]
    for k in (
        "nodata",
        "actual_lead_loss",
        "veto",
        "proposed",
        "rejected",
        "cd_rejected",
        "late_onset_candidates",
        "move_in_cd",
        "cd_decisions",
        "override",
        "opportunity",
        "opportunity_hurt",
        "survivor_cast",
        "contact",
        "evade_contact",
        "survivor_hit",
        "source_loss",
        "alive_overlap",
        "same_instance_pass",
    ):
        result[k] = sum(t[k] for t in valid)
    result["aligned_p95"] = pct([t["aligned_end"] for t in valid if t["kill"]], 95)
    result["survivor_hurt_rate"] = (
        result["opportunity_hurt"] / result["opportunity"] if result["opportunity"] else None
    )
    result["opportunity_valid_rate"] = result["opportunity"] / len(valid) if valid else None
    result["mean_switch_cost"] = (
        (result["unchanged"] + result["ineffective_return"]) / len(valid) if valid else None
    )
    return result


def compare(group, domain, cohort, pairs, details):
    ix = {(t["name"], t["rep"], t["arm"], t["lead"]): t for t in group}
    leftkeys = sorted({(r["arm"], r["lead"]) for r in group})
    for left in leftkeys:
        for right in leftkeys:
            if left == right:
                continue
            a = [t for t in group if (t["arm"], t["lead"]) == left]
            selected = [(t, ix[t["name"], t["rep"], *right]) for t in a]
            label = dict(
                domain=domain, cohort=cohort, a=left[0], lead_a=left[1], b=right[0], lead_b=right[1]
            )
            for t, u in selected:
                details.append(
                    label
                    | dict(
                        name=t["name"],
                        rep=t["rep"],
                        id_a=t["id"],
                        id_b=u["id"],
                        valid=not t["technical"] and not u["technical"],
                        same_near=t["near"] == u["near"],
                        same_first=t["slot"] == u["slot"],
                        **{
                            k + "_" + side: r[k]
                            for side, r in (("a", t), ("b", u))
                            for k in METRICS
                        },
                    )
                )
            for k in (*METRICS, "assigned_clean", "safety_time"):
                values = []
                for t, u in selected:
                    if k != "assigned_clean" and (t["technical"] or u["technical"]):
                        continue
                    if k in ("frames", "aligned_end") and not (t["kill"] and u["kill"]):
                        continue
                    if k == "safety_time":

                        def rank(v):
                            return (
                                v["kill"],
                                v["clean"],
                                -v["loss"],
                                -v["aligned_end"] if v["kill"] else -v["limit"],
                                -v["miss"],
                            )

                        value = (rank(t) > rank(u)) - (rank(t) < rank(u))
                    else:
                        field = k.removeprefix("assigned_")
                        value = (t[field] - u[field]) * (1 if field in ("kill", "clean") else -1)
                    values.append((t["name"], value))
                for unit in ("trial", "opening"):
                    results = (
                        [v for name, v in values]
                        if unit == "trial"
                        else [
                            sum(v for name, v in values if name == z)
                            for z in sorted({n for n, v in values})
                        ]
                    )
                    pairs.append(
                        label
                        | dict(
                            metric=k,
                            unit=unit,
                            n=len(results),
                            wins=sum(v > 0 for v in results),
                            ties=sum(v == 0 for v in results),
                            losses=sum(v < 0 for v in results),
                            advantage=sum(results),
                        )
                    )


def tabulate(out, packages):
    table = []
    by = []
    catalog = {}
    summary = []
    contrasts = []
    details = []
    condition = []
    bundle = []
    for phase, (trials, raw, simulation) in packages.items():
        for domain, records in (("live", trials), ("sim", simulation)):
            data = [
                features(t, raw[t["id"]] if domain == "live" else t, domain, phase) for t in records
            ]
            table += data
            for cohort in sorted({r["cohort"] for r in data}):
                group = [t for t in data if t["cohort"] == cohort]
                compare(group, domain, cohort, contrasts, details)
                for arm, lead in sorted({(t["arm"], t["lead"]) for t in group}):
                    batch = [t for t in group if t["arm"] == arm and t["lead"] == lead]
                    tag = dict(domain=domain, cohort=cohort, arm=arm, lead=lead)
                    stats_all = metrics(batch)
                    summary.append(tag | stats_all)
                    catalog[f"{domain}/{cohort}/{arm}/{lead}"] = stats_all
                    for name in sorted({t["name"] for t in batch}):
                        part = [t for t in batch if t["name"] == name]
                        by.append(tag | dict(name=name) | metrics(part))
                    for name in sorted({t["group"] for t in batch}):
                        condition.append(
                            tag
                            | dict(family=name)
                            | metrics([r for r in batch if r["group"] == name])
                        )
            if phase == "exam":
                for arm in sorted({r["arm"] for r in data}):
                    part = [r for r in data if r["arm"] == arm]
                    bundle.append(dict(domain=domain, arm=arm) | metrics(part))
    gaps = []
    for name, t in catalog.items():
        if not name.startswith("live/"):
            continue
        r = catalog["sim/" + name[5:]]
        for key in (
            "clean_rate",
            "kill_rate",
            "clean_valid_rate",
            "loss",
            "worst",
            "median",
            "p95",
            "active",
            "miss_rate",
            "rejected",
            "opportunity",
            "post_loss",
        ):
            gaps.append(
                dict(
                    exam=name[5:],
                    metric=key,
                    live=t[key],
                    sim=r[key],
                    gap=(t[key] - r[key]) if None not in (t[key], r[key]) else None,
                )
            )
    for file, data in (
        ("episodes", table),
        ("by-program", by),
        ("by-family", condition),
        ("groups", summary),
        ("exam-total", bundle),
        ("comparisons", contrasts),
        ("matches", details),
        ("gaps", gaps),
        ("opportunities", [r for r in table if r["opportunity"]]),
    ):
        csvout(out / (file + ".csv"), data)
    write(out / "summary.json", catalog)
    write(out / "failures.json", [t for t in table if not t["clean"]])
    return table, catalog


def markdown(out, stats):
    text = [
        "# V5.1.1 · 独立验收全表",
        "",
        "[逐帧回放](replay.html) · [全部回合](episodes.csv) · [按物理起点](by-program.csv) · [按场景](by-family.csv) · [配对胜平负](comparisons.csv) · [两端差距](gaps.csv) · [所有失败](failures.json)",
        "",
        "每个策略在每个起点有三次分配。按同一准备程序和重复号配对，真机随机流不保证相同。有效分母剔除未满足准备条件或技术异常的回合，全部分配列保留这些失败。时间只统计成功双杀。",
        "",
    ]
    for key, label in TITLES.items():
        block = sorted(
            [n for n in stats if n.startswith("live/" + key + "/")],
            key=lambda n: (list(NAMES).index(n.split("/")[2]), int(n.split("/")[3])),
        )
        text.extend(
            [
                f"## {label}",
                "",
                "| 控制器 | 提前帧 | 双杀 / 分配 | 无伤 / 分配 | 无伤 / 有效 | 累计 / 最坏承伤 | 中位 / P95 帧 | 模拟无伤 | 真机差 pp |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for name in block:
            a = stats[name]
            b = stats["sim/" + name[5:]]
            _, _, arm, l = name.split("/")
            text.append(
                f"| {NAMES[arm]} | {l} | {a['kill']}/{a['n']} | {a['clean']}/{a['n']} | {a['clean_valid']}/{a['valid']} | {a['loss']:g} / {a['worst']} | {a['median']} / {a['p95']} | {b['clean']}/{b['n']} | {100 * (a['clean_rate'] - b['clean_rate']):+.1f} |"
            )
        text.extend(
            [
                "",
                "| 控制器 | 提前帧 | 空挥 / 判定 | 冲刺请求 / 启动 | 冷却中未启动 | 主动 / 未改键 | 快速回切 / 其中无效 | 前摇机会 / 有效 | 机会内受伤 | 首杀后承伤 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for name in block:
            a = stats[name]
            _, _, arm, l = name.split("/")
            ratio = f"{a['opportunity_hurt']}/{a['opportunity']}" if a["opportunity"] else "缺样"
            text.append(
                f"| {NAMES[arm]} | {l} | {a['miss']}/{a['casts']} | {a['dash_requests']}/{a['dash_starts']} | {a['cd_rejected']} | {a['active']}/{a['unchanged']} | {a['rapid_return']}/{a['ineffective_return']} | {a['opportunity']}/{a['valid']} | {ratio} | {a['post_loss']:g} |"
            )
        text.append("")
    text.extend(
        [
            "前摇机会指首杀帧另一只仍在可见前摇。实际出招、同实例接触、接触回避和机会内承伤分别记录在 [接战机会明细](opportunities.csv)。没有机会不记防御成功。按世界时间对齐的时长、提前阶段承伤和重复键估计见 [完整组表](groups.csv)。",
            "",
            "[首 32 帧和准备末 32 帧](handoff-32.csv) · [选择与输入核验](actions.csv.gz) · [同状态干预](effects.csv) · [首次分歧](differences.csv)",
            "",
        ]
    )
    (out / "RESULTS.md").write_text("\n".join(text), encoding="utf8", newline="\n")
