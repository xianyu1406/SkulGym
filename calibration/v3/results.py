"""Report generator. The scoring logic is pinned separately in eval_combat.py."""

from data import OUT, events, load, read, stats, write
from eval_combat import reduce, run

SPLITS = {"blind": "冻结后盲测", "holdout": "留出", "fit": "开发"}
GROUPS = {
    "autonomous": "所有自主场景",
    "profile_archer": "弓手场景",
    "profile_ent": "树精场景",
    "profile_entry": "入口空场",
    "profile_targets": "外供敌人框",
    "ground_press": "地面普攻输入",
    "air_press": "空中普攻输入",
    "skill1": "头骨投掷输入",
    "skill2": "回收输入",
    "handoff": "跨动作衔接",
    "dodge": "近战闪避",
    "arrow_dodge": "箭矢闪避",
    "arrow_chain": "箭矢连冲或中断",
    "group_turn": "反向轻点",
    "group_chain": "连段",
    "group_hurt": "受击后衔接",
    "group_combined": "同时按键",
    "group_inbound": "自然接敌",
    "group_ranged": "接近弓手",
}
LABELS = {
    "start": "动作启动",
    "attack": "战斗出招",
    "cast": "瞬时判定",
    "end": "收招",
    "fire": "发射头骨",
    "touch": "对敌结算接触",
    "hit": "对敌扣血",
    "contact": "来袭接触",
    "hurt": "受击扣血",
    "evade": "接触回避",
    "mask": "输入可接受",
}
TIMES = {
    "onset": "战斗起手",
    "cast": "判定",
    "hit": "对敌扣血",
    "hurt": "受击",
    "first_hit": "首次命中",
    "recovery": "动作结束至空闲",
    "first_recovery": "首次回到空闲",
}
ERRORS = {
    "max_x": "每条最大水平误差",
    "max_y": "每条最大垂直误差",
    "hp_error": "末帧生命误差",
    "damage_error": "累计输出误差",
    "cd1_ticks": "最大投掷冷却误差（帧）",
    "cd2_ticks": "最大回收冷却误差（帧）",
    "land": "落点水平误差",
    "landing_frames": "落地帧误差",
    "knockback": "受击后十帧净水平位移误差",
}


def extra(out, device):
    ts = [t for label in ("challenge", "boundary", "late") for t in load(label)]
    dest = out / "challenge"
    dest.mkdir(exist_ok=True)
    rows, _ = run(ts, dest, device)
    records = []
    for t, r in zip(ts, rows, strict=True):
        last = None
        mode = "neutral"
        contacts = []
        for i, s in enumerate(t.states):
            for e in events(s):
                if e["src"] == t.player and e["kind"] == "start":
                    if e["tag"] == "Dash":
                        mode = "chain" if last else "single"
                        last = i
                    elif e["tag"] == "Jump" and last:
                        mode = "jump_cancel"
                if e["dst"] == t.player and e["kind"] == "health":
                    contacts.append(
                        [i, i - last + 1 if last else None, mode, e["amount"], s["evasion"]]
                    )
        records.append(
            dict(
                file=t.key,
                expected=t.case["attempt_age"],
                observed=contacts,
                sim=r["labels"]["sim"],
            )
        )
    write(dest / "challenge.json", {"n": len(ts), "contacts": records, "metrics": reduce(rows)})
    return records


def event_str(v):
    return f"{v['tp']} / {v['fn']} / {v['fp']} / {v['n']}"


def report(out):
    groups = read(out / "scores.json")
    types = read(out / "by_type.json")
    rows = read(out / "events.json")
    audit = read(out / "audit.json")
    ext = read(out / "challenge/challenge.json")
    contacts = read(out / "contacts.json")
    detail = {}
    for split in groups:
        chosen = [r for r in rows if r["split"] == split and r["profile"] != "targets"]
        for kind in ("Melee", "Projectile"):
            for name in ("contact", "hurt", "evade"):
                matches = [
                    (abs(x - y), r["file"])
                    for r in chosen
                    for x, y, key in r["score"][name]["matched"]
                    if key == kind
                ]
                miss = sum(key == kind for r in chosen for _, key in r["score"][name]["missing"])
                false = sum(key == kind for r in chosen for _, key in r["score"][name]["extra"])
                detail[split, kind, name] = {
                    "tp": len(matches),
                    "fp": false,
                    "fn": miss,
                    "n": len(matches) + miss,
                    "error": stats([x for x, _ in matches]),
                    "worst_case": max(matches)[1] if matches else None,
                }
    write(out / "traffic.json", {".".join(key): v for key, v in detail.items()})
    lines = [
        "# V3 战斗差分验收",
        "",
        "观察窗内每次事件只匹配一次。预先固定的容差为 ±2 帧，按动作类型、目标槽或来袭类别匹配。事件列依次为 **匹配 / 漏判 / 误判 / 真机事件总数**。当分母为 0 时无正例证据。输入掩码分母是按下次数，真阴性另列在机器可读结果中。",
        "",
        "同一输入与初始站位独立推进。外供敌人框行复用对应的真机片段，只输入前一个采样门的两个目标框，不输入真机玩家位置或扣血结果。它只考核对敌碰撞，不能用于判断自主追踪或防御。各专题会重叠，不可累加。",
        "",
        "[交互对照](compare.html) · [逐帧数据](frames.csv.gz) · [全部事件](events.json) · [首次分歧](divergences.json) · [原始文件索引](index.csv) · [独立来源分层](traffic.json)",
        "",
    ]
    for split, title in SPLITS.items():
        data = groups[split]["autonomous"]
        lines.extend(
            [
                f"## {title} · {data['n']} 条自主片段",
                "",
                "| 项目 | 匹配 | 漏判 | 误判 | 真机总数或掩码请求数 |",
                "|---|---:|---:|---:|---:|",
            ]
        )
        for k, v in data["events"].items():
            lines.append(f"| {LABELS[k]} | {v['tp']} | {v['fn']} | {v['fp']} | {v['n']} |")
        lines.extend(
            [
                "",
                f"按下 {data['presses']} 次，其中 {data['no_response']} 次在规定缓冲窗内未观察到同类启动。有 {data['first']} 条出现首个状态分歧。对敌扣血按目标分别计数，单次判定可以击中多个目标。",
                "",
                "| 场景或输入子集 | 片段 | 起手 | 判定 | 对敌扣血 | 受击 | 回避 |",
                "|---|---:|---|---|---|---|---|",
            ]
        )
        merged = groups[split] | types[split]
        for key, zh in GROUPS.items():
            if not merged.get(key, {}).get("n"):
                continue
            x = merged[key]
            items = [
                event_str(x["events"][k])
                if key != "profile_targets" or k not in ("hurt", "evade")
                else "不适用"
                for k in ("attack", "cast", "hit", "hurt", "evade")
            ]
            lines.append(f"| {zh} | {x['n']} | " + " | ".join(items) + " |")
        lines.extend(["", "| 来袭来源 | 接触 | 扣血 | 接触后回避 |", "|---|---|---|---|"])
        for key, zh in (("Melee", "近战"), ("Projectile", "弹体")):
            lines.append(
                f"| {zh} | "
                + " | ".join(event_str(detail[split, key, k]) for k in ("contact", "hurt", "evade"))
                + " |"
            )
        lines.extend(["", "| 绝对误差 | 样本 | 中位数 | P95 | 最大 |", "|---|---:|---:|---:|---:|"])
        for part, dictionary in (("timing", TIMES), ("errors", ERRORS)):
            for k, v in data[part].items():
                if not v["n"]:
                    continue
                lines.append(
                    f"| {dictionary[k]}{'（帧）' if part == 'timing' else ''} | {v['n']} | {v['median']:.6f} | {v['p95']:.6f} | {v['worst']:.6f} |"
                )
        lines.extend(
            [
                "",
                "首次命中和首次回空闲按双方都有事件的轨迹比较，不截断为 ±2 帧。其余计时误差基于匹配对。落点按各自落地时点比较，漏落地和多落地分别有 "
                + str(data["landing_missed"])
                + "、"
                + str(data["landing_extra"])
                + " 次。受击后位移含同期其他移动，不能全部归因于单次击退。",
                "",
            ]
        )
    lines.extend(
        [
            "## 保护边界和缺失证据",
            "",
            "表中只计实际出现的独立结算接触。无接触不会算作成功回避。盲测结束后补采的 44 条近战挑战单列展示，模型和评分代码未改动。补充样本按普通冲刺与跳跃中断分列。",
            "",
            "| 实际冲刺年龄 | 原自然近战 | 原自然箭矢 | 补充近战 · 单冲 | 补充近战 · 跳跃中断 |",
            "|---:|---|---|---|---|",
        ]
    )
    for age in (12, 13, 14, 15):
        strings = []
        for kind in ("Melee", "Projectile", "single", "jump_cancel"):
            hits = (
                [e["result"] for e in contacts if e["kind"] == kind and e["dash_age"] == age]
                if kind in ("Melee", "Projectile")
                else [
                    "damage" if a > 0 else "evade" if ev else "unknown"
                    for t in ext["contacts"]
                    for _, j, ctx, a, ev in t["observed"]
                    if j == age and ctx == kind
                ]
            )
            strings.append(
                f"回避 {hits.count('evade')}，扣血 {hits.count('damage')}，合计 {len(hits)}"
            )
        lines.append(f"| {age} | " + " | ".join(strings) + " |")
    lines.extend(
        [
            "",
            "连冲与跳跃中断的接触按最后一次冲刺重算帧龄。具体场景见 [原始接触清单](contacts.json) 和 [补充试验](challenge/challenge.json)。",
            "",
            "## 重复波动与字段可用性",
            "",
            f"评分集 {audit['counts']['ticks']:,} 个物理帧。逐帧缺失数、角色与弹体标识、攻击判定形状及场景干扰见 [审计结果](audit.json)。实机按键、Unity 帧、有效步长、角色步长、碰撞与回避标记可在压缩逐帧表中复查。",
            "",
            "| 输出动作 | 结算次数 | 实际伤害取值及频数 |",
            "|---|---:|---|",
        ]
    )
    for name, v in audit["damage"].items():
        lines.append(
            f"| {name} | {sum(v.values())} | "
            + "，".join(f"{k} × {n}" for k, n in v.items())
            + " |"
        )
    lines.extend(
        [
            "",
            f"记录的可暴击结算 {audit['counts'].get('crit_eligible', 0)} 次，标记暴击 {audit['counts'].get('crit', 0)} 次。样本不能确定真实暴击概率或倍率。校准配置采用非暴击中位数。",
            "",
        ]
    )
    (out / "VALIDATION.md").write_text("\n".join(lines), encoding="utf8")


if __name__ == "__main__":
    folder = OUT / "final"
    extra(folder, "cuda")
    report(folder)
