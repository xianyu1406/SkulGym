"""Derive timing and failure evidence without relabeling the frozen results."""

import numpy as np
from collections import Counter
from shared5 import OUT, CFG, read, rows, write, csvread, csvout
from tables5 import stats, compare, NAMES


def analyze(folder, batches):
    cases = []
    switch = []
    paths = []
    incidents = []
    all_paired = []
    for stage, (trials, raw, sim) in batches.items():
        gaps = {int(q["id"]): q for q in csvread(folder / f"{stage}-differences.csv")}
        for r, v in zip(trials, sim, strict=True):
            i = r["id"]
            s = r["summary"]
            u = v["summary"]
            common = {
                k: r.get(k)
                for k in (
                    "id",
                    "split",
                    "name",
                    "binding",
                    "rep",
                    "lead",
                    "policy",
                    "slot",
                    "near",
                    "prefix_loss",
                )
            }
            common["stage"] = stage
            cause = ""
            before = None
            if not s["clean"] or not u["clean"]:
                f = raw.get(i, {}).get("frames", [])
                d = next((j for j, t in enumerate(f) if t["loss"]), None)
                sim_d = next((j for j, t in enumerate(v["frames"]) if t["loss"]), None)
                details = gaps.get(i, {})
                at = details.get("first_cmd")
                timing = None
                if s["technical"] or u["technical"]:
                    prefix = [e for e in rows(OUT / stage / r["file"]) if e["kind"] == "prep"]
                    before = next((j for j, t in enumerate(prefix, 1) if t["loss"]), None)
                    cause = "preparation" if before else "invalid_or_technical"
                elif d is None:
                    cause = "simulation_only"
                elif sim_d is None:
                    cause = "live_only"
                else:
                    timing = d - sim_d
                    cause = (
                        "shared_before_command_gap"
                        if not at or int(at) > max(d, sim_d) + 1
                        else "different_commands_before_hurt"
                    )
                frame = f[d] if d is not None else None
                incidents.append(
                    common
                    | dict(
                        live=s["status"],
                        sim=u["status"],
                        reason=cause,
                        prep_hurt_frame=before,
                        first_hurt=d + 1 if d is not None else None,
                        sim_hurt=sim_d + 1 if sim_d is not None else None,
                        hurt_dt=timing,
                        source=([a[0] for a in frame["contacts"] if a[2] > 0] if frame else []),
                        cd_before=round((f[d - 1] if d else raw[i]["initial"])["cd"] * 42)
                        if frame
                        else None,
                        post_first=s["post_loss"],
                        live_loss=s["loss"],
                        sim_loss=u["loss"],
                        first_cmd=at,
                        first_pos=details.get("first_x"),
                        first_wind=details.get("first_wind"),
                        first_hp=details.get("first_hp"),
                        matched_input_loss=details.get("fixed_loss"),
                        live_slot=r.get("slot"),
                        sim_slot=v.get("slot"),
                        file=r["file"],
                    )
                )
            if i not in raw:
                continue
            init = raw[i]["initial"]
            world = init["world"]
            frames = raw[i]["frames"]
            sim_init = v["initial"]
            if s["switched"]:
                j = s["first"]
                f = frames[j - 1]
                k = 1 - r["slot"]
                b = f["actors"][k]
                h = s["next_hit"]
                switch.append(
                    common
                    | dict(
                        from_id=r["ids"][r["slot"]],
                        to_id=r["ids"][k],
                        tick=j,
                        within_window=(j - 1) % 4 + 1,
                        first_command_after=j + 1 + (4 - j % 4) % 4,
                        hp=b["hp"],
                        wind=b["wind"],
                        phase=b["phase"],
                        dx=b["x"] - f["x"],
                        cd=round(f["cd"] * 42),
                        next_hit=h,
                        delay=s["hit_delay"],
                        end=s["second"],
                        finish=s["finish_delay"],
                        post=s["post_loss"],
                        end_enemy_count=s["remaining"],
                        file=r["file"],
                    )
                )
            cases.append(
                common
                | dict(
                    hash=r["hash"],
                    spawn_ids=r["ids"],
                    map=world["map"],
                    room=world["room"],
                    initial=world["enemy_count"],
                    live_order=r["near"],
                    sim_order=v["near"],
                    slot_same=r["slot"] == v["slot"],
                    sim_slot=v["slot"],
                    distance0=abs(init["actors"][0]["x"] - init["x"]),
                    distance1=abs(init["actors"][1]["x"] - init["x"]),
                    sim_distance0=abs(sim_init["actors"][0]["x"] - sim_init["x"]),
                    sim_distance1=abs(sim_init["actors"][1]["x"] - sim_init["x"]),
                    final=s["remaining"],
                    wave=s["wave_empty"],
                    gate=s["exit_available"],
                    confirmed=s["room_confirmed"],
                    room_change=any(q["world"]["room"] != world["room"] for q in frames),
                    exit_types=world["exit_types"],
                    external=s["external"],
                )
            )
    csvout(folder / "binding-and-room.csv", cases)
    csvout(folder / "switch-evidence.csv", switch)
    csvout(folder / "incidents.csv", incidents)
    # Keep assignment success denominators. Also give a separate, symmetric valid-start view.
    for domain in ("live", "sim"):
        ep = read_ep(folder, domain)
        for label in ("first", "final"):
            test = [t for t in ep if t["split"] == label]
            for p in sorted({t["policy"] for t in test}):
                allocated = [t for t in test if t["policy"] == p]
                valid = [t for t in allocated if not t["technical"]]
                report = stats(valid)
                paths.append(
                    dict(
                        domain=domain,
                        stage=label,
                        policy=p,
                        allocated=len(allocated),
                        excluded_from_conditional=len(allocated) - len(valid),
                        all_clean=sum(t["clean"] for t in allocated),
                        all_dual=sum(t["kill"] for t in allocated),
                        **report,
                    )
                )
            if label == "final":
                bad = {(t["name"], t["binding"], t["rep"]) for t in test if t["technical"]}
                valid = [t for t in test if (t["name"], t["binding"], t["rep"]) not in bad]
                for p in ("guard", "frozen"):
                    all_paired += compare(
                        [t for t in valid if t["policy"] == "candidate"],
                        [t for t in valid if t["policy"] == p],
                        "candidate-" + p,
                        "valid_start",
                        domain,
                    )
    csvout(folder / "valid-starts.csv", paths)
    csvout(folder / "valid-pairs.csv", all_paired)
    return paths


def read_ep(folder, domain):
    def cast(v):
        if v == "True":
            return True
        if v == "False":
            return False
        if not v:
            return None
        try:
            return float(v) if "." in v else int(v)
        except ValueError:
            return v

    return [
        {k: cast(v) for k, v in q.items()}
        for q in csvread(folder / "episodes.csv")
        if q["domain"] == domain
    ]


def report(folder):
    stats = read(folder / "summary.json")
    md = [
        "# V5.0 真实连续作战与自主仿真",
        "",
        "[交互回放](replay.html) · [计分明细](episodes.csv) · [起点对照](conditions.csv) · [首杀切换证据](switch-evidence.csv) · [伤害与异常](incidents.csv) · [实体和房间](binding-and-room.csv)",
        "",
        "双杀要求两只初始绑定树精均有可归因的真实死亡。切换只在初始优先目标先死亡后发生。表格按预分配数量计分，时间仅统计完成双杀的回合。模拟器中仍推进了未满足准备条件的轨迹用于诊断，准备失败均计入失败分母。另附 [有效接管后的统计](valid-starts.csv)。",
        "",
    ]
    for label, title in (("first", "第一轮冻结验证"), ("final", "候选模型新盲测")):
        md.extend(
            [
                "## " + title,
                "",
                "| 策略 | 真机双杀 | 无伤 | 模拟双杀 | 模拟无伤 | 真机无伤差值 pp | 真机承伤 | 真机中位 / P95 帧 | 模拟中位 / P95 帧 | 空挥 / 判定 | 冲刺请求 / 生效 | 异常 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        names = ["frozen", "guard"] if label == "first" else ["candidate", "frozen", "guard"]
        for p in names:
            a, b = [stats[f"{d}/{label}/{p}/all"] for d in ("live", "sim")]
            n = a["n"]
            md.append(
                f"| {NAMES[p]} | {a['kill']}/{n} | {a['clean']}/{n} | {b['kill']}/{n} | {b['clean']}/{n} | {100 * (a['clean'] - b['clean']) / n:+.1f} | {a['loss']:g} | {a['median']:g} / {a['p95']:g} | {b['median']:g} / {b['p95']:g} | {a['miss']}/{a['casts']} | {a['dash_requests']}/{a['dash_starts']} | {a['technical']} |"
            )
        md.extend(
            [
                "",
                "| 真机策略 | 切换 | 非优先先死 | 同帧双杀 | 切换再命中 | 另一只前摇中 | 剩余 HP 中位 | 再命中中位 / P95 帧 | 再击杀中位 / P95 帧 | 切换后承伤 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for p in names:
            r = stats[f"live/{label}/{p}/all"]
            md.append(
                f"| {NAMES[p]} | {r['switched']} | {r['other_first']} | {r['same_tick']} | {r['follow']}/{r['switched']} | {r['switch_wind']} | {r['switch_hp']} | {r['hit_median']} / {r['hit_p95']} | {r['finish_median']} / {r['finish_p95']} | {r['after_switch']:g} |"
            )
        md.append("")
    md.extend(
        [
            "## 长冷却配对回归",
            "",
            "排除两个独立诊断起点后，下表只含 8 个已公开的冷却起点。每个起点按物理槽 0 和 1 各重复两次。前移组从原时刻前 16 帧接管，所有损失均计入，统一在原时刻后 720 帧截止。",
            "",
            "| 策略 | 接管 | 双杀 | 真机无伤 | 模拟无伤 | 真机承伤 | 提前区间承伤 | 真机用时中位 / P95 | 对齐中位 / P95 | 空挥 / 判定 | 冲刺请求 / 生效 |",
            "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    table = csvread(folder / "cold-groups.csv")
    for t in table:
        if t["group"] != "cold8" or t["domain"] != "live":
            continue
        y = next(
            q
            for q in table
            if q["domain"] == "sim" and all(q[k] == t[k] for k in ("group", "policy", "lead"))
        )
        md.append(
            f"| {NAMES[t['policy']]} | 提前 {t['lead']} | {t['kill']}/{t['n']} | {t['clean']}/{t['n']} | {y['clean']}/{y['n']} | {t['loss']} | {t['early_loss']} | {t['median']} / {t['p95']} | {t['world_median']} / {t['world_p95']} | {t['miss']}/{t['casts']} | {t['dash_requests']}/{t['dash_starts']} |"
        )
    md += [
        "",
        "[冷却原始逐局](cold-all.csv) · [按起点和策略](cold-groups.csv) · [配对胜平负](cold-comparisons.csv) · [主试验胜平负](pairs.csv) · [两端差距](gaps.csv)",
        "",
        "两端按初始分布配对，真机不同回合不假设内部随机流相同。物理起点级胜负按同一起点的两个优先槽和两次重复的差值总和计算。房间确认同时要求观测到波次为空、全局敌人数为零和至少一个已激活且可交互的出口。",
        "",
    ]
    (folder / "RESULTS.md").write_text("\n".join(md), encoding="utf8", newline="\n")
