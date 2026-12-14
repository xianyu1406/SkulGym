"""Explanatory visuals derived strictly from already closed and scored batches."""

from basech import *
from publish import para, links, a, rate, table, block, esc, number
from chapter_table import aggregate, assemble


def controls(q):
    path = LOG / "versions" / q["name"] / "configs/ch1/interventions.json"
    config = read(path) if path.is_file() else {}
    return " · ".join(k for k, v in config.items() if v is True) or "基础版"


def damage_chart(rows):
    if not rows:
        return ""
    width, h = 910, 86 + len(rows) * 52
    maximum = max(100, max(max(q["loss"] or 0, q["gain"] or 0, q["shield"] or 0) for q in rows))
    k = 463 / maximum
    lines = [
        f'<svg viewBox="0 0 {width} {h}" role="img" aria-label="每局扣血与实际恢复"><rect width="100%" height="100%" rx="10" fill="#f1f6f7"/>'
    ]

    def text(x, y, val, color="#244959", size=14):
        lines.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{color}">{esc(val)}</text>')

    text(18, 27, "起点")
    for x, lab, col in [
        (155, "实际扣血", "#ab4d30"),
        (270, "实际恢复", "#006f63"),
        (409, "护盾吸收", "#4464ad"),
    ]:
        lines.append(f'<rect x="{x}" y="15" width="11" height="12" rx="2" fill="{col}"/>')
        text(x + 17, 27, lab, col)
    text(625, 27, "实扣 / 恢复 / 盾")
    text(772, 27, "最终状态")
    for i, q in enumerate(rows):
        sy = 53 + 52 * i
        text(18, sy + 7, f"{q['batch']} · {q['id']}")
        for f, col, dy in [
            ("loss", "#ab4d30", -9),
            ("gain", "#006f63", 3),
            ("shield", "#4464ad", 15),
        ]:
            amount = q[f] or 0
            lines.append(
                f'<rect x="143" y="{sy + dy}" width="{k * amount:.2f}" height="8" rx="2" fill="{col}"/>'
            )
        text(625, sy + 7, " / ".join(number(q[f], 1) for f in ("loss", "gain", "shield")))
        label = (
            "已过章"
            if q["full"]
            else "死亡"
            if q["died"]
            else "超时"
            if "timeout" in q["status"]
            else "待核"
        )
        text(772, sy + 7, label + " · " + number(q["hp"], 1), "#006f63" if q["full"] else "#99432d")
    text(
        18,
        h - 13,
        "同一局可多次治疗，累计扣血可大于 100。技术异常未确认的数值记为缺失。",
        "#486677",
        13,
    )
    return "".join(lines) + "</svg>"


def short_review(sheets):
    labels = [v["name"] for q, v, z in sheets]
    if not labels:
        return ""
    stats, _ = assemble(labels)
    starts = stats["starts"]
    dev = [x for x in starts if x["scope"] == "chapter-dev"]
    frozen = [q for q, v, z in sheets if v["version"] == "chapter-eval"]
    isolated = [x for x in starts if x["scope"] == "boss-dev"]
    counts = []

    def summary(label, subset):
        if not subset:
            return
        p = aggregate(subset, label)
        counts.append(
            [
                label,
                len(subset),
                p["seeds"],
                p["technical"],
                p["dead"],
                p["timeouts"],
                p["mid_clear"],
                p["second_shop"],
                p["boss"],
                p["kill"],
                str(p["full"]) if subset[0]["scope"] != "boss-dev" else "仅练习",
            ]
        )

    summary("入口开发与诊断", dev)
    summary("其中同起点复测", [x for x in dev if x["repeated"]])
    summary("独立关底", isolated)
    for q in frozen:
        summary(esc(q["name"]), [x for x in starts if x["batch"] == q["name"]])
    b = block("01", "从开局到章节响应")
    b += table(
        [
            "组别",
            "分配",
            "不同种子",
            "技术异常",
            "死亡",
            "超时",
            "通过中段",
            "第二次商店",
            "关底到达",
            "击杀",
            "整章完成",
        ],
        counts,
    )
    b += para(
        "同起点复测已经计入开发总数。不同冻结批次各自保留全部十个分配。这里的中段通过要求达到实际遭遇、造成归属输出并在清场后过门。商店只按商人组件识别，既不按房间序号推断，也不把到店计作购物。"
    )
    if frozen:
        last = frozen[-1]["name"]
        rows = [q for q in starts if q["batch"] == last]
        b += damage_chart(rows)
        b += block("02", "最后一批的生存与资源")
        b += table(
            [
                "编号",
                "实际战斗房通过",
                "中段离房 HP",
                "实付装备",
                "进食净增 HP",
                "受伤溢出",
                "上限联动恢复",
                "未解差额",
                "结束场景",
            ],
            [
                [
                    q["id"],
                    rate(q["battle_cleared"], q["battles"]),
                    number(q["mid_exit_hp"]),
                    q["bought"],
                    number(q["food_net_gain"]),
                    number(q["overflow"]),
                    number(q["cap_linked"]),
                    number(q["residual"], 5),
                    esc(q["last_room"] or "未进入"),
                ]
                for q in rows
            ],
        )
        b += para(
            "战斗房通过列只统计普通战斗房，分母为实际进入数量，不能替代整章分母。金币和装备变化核对在每个回执上进行。进食净增 HP 取交易前后差额，属于实际恢复的一部分，不额外累计。"
        )
    else:
        b += damage_chart(dev[-5:])
    return b


def technical_review(sheets):
    h = LOG / "contact/telegraph1/risk01"
    if not (h / "results.json").is_file():
        return ""
    v = read(h / "results.json")
    selection = read(h / "selected.json")
    rows = []
    for seed in read(h / "config.json")["rng"]:
        steps = csvread(h / str(seed) / "learning.csv")
        info = read(h / str(seed) / "best.json")
        rows.append(
            [
                seed,
                len(steps),
                info["epoch"],
                number(info["score"], 4),
                number(np.median([float(x["samples_per_second"]) for x in steps])),
                number(max(float(x["peak_mib"]) for x in steps), 1),
                a(h / str(seed) / "learning.csv", "曲线"),
                a(h / str(seed) / "chosen.npz", "权重"),
            ]
        )
    b = block("01", "受击事件嵌套时的输出归属")
    b += para(
        "首批盲测第七局同时触发了装备追加效果。第 31,124 帧由 947 降至 888，真实扣除 59，按旧的首尾相减累计为 79。修复后按目标分开保存尚未闭合的前置回执，任一段已经观察到的生命下降只分配一次。整批发现 54 处目标与帧的组合存在差异，原表合计高估 953，其中树人 15 处共高估 324。两段有效输出从 1,192 和 1,291 修正为 1,079 和 1,080。再次核对实体死亡、首领计数、章末交互和下一章位置响应，仍为 1/10。"
    )
    b += para(
        "原始会话、首轮实时日志和旧计分表保持原样。本报告的输出列采用独立复核的去重值。玩家扣血来自另一套按顺序计算的生命账本，未因本次修正改变。"
    )
    b += links(
        [
            (BASE / "outledger.py", "标准库复算"),
            (LOG / "outgoing/final01/events.csv", "原值与校正值"),
            (LOG / "outgoing/final01/corrections.json", "复核明细"),
            (LOG / "replay/final01-net.html", "首批复核回放"),
        ]
    )
    b += block("02", "局部运动学习与接触预测分别验收")
    b += para(
        f"离线短期风险预测取已经评分的旧轨迹，共训练 {number(v['fit'])} 个窗口，验证 {number(v['validation'])} 个，留出 {number(v['held'])} 个。按基础布局分组，按实际种子去重隔离，另有 {number(v['quarantined'])} 个跨组窗口不使用。每个候选用两项预警的验证 F1 加权选型。先锁定种子 {selection['seed']}，再运行离线测试。"
    )
    b += table(
        ["种子", "轮数", "选中轮次", "验证分", "样本/秒中位数", "峰值 MiB", "日志", "参数"], rows
    )
    b += para(
        "吞吐量为每轮更新前后同步计时的 GPU 样本处理速度，不是环境决策帧率。显存取 PyTorch 已分配峰值。时间未计入真机、提取特征与离线复核。"
    )
    b += table(
        ["模型", "未来窗口", "真实阳性", "告警", "命中", "精确率", "召回率", "F1"],
        [
            [
                "接触网络" if r["method"] == "MLP" else "现有告警",
                "2–11 帧" if r["head"] == 0 else "12–25 帧",
                r["positive"],
                r["alarms"],
                r["tp"],
                number(r["precision"], 3),
                number(r["recall"], 3),
                number(r["f1"], 3),
            ]
            for r in v["performance"]
            if r["group"] == "all"
        ],
    )
    b += para(
        "阳性包括护盾、回避和真实损血，表示接触。新网络在短期告警上落后，暂未接管防御。运动网络通过的局部任务不等于掌握全章，整章路线选择和操作仲裁仍大量依赖人工规则。"
    )
    b += block("03", "从动作意图到实际结果")
    b += para(
        "复查四批观测，920 次完整且未取消的战斗冲刺覆盖 24 帧，其中回避标志均只持续到第 13 帧。对位移足够的 267 次连冲，精灵朝向能判对 195 次。最后一次非零水平输入在这些样本上判对 267 次。命中后的保护、已释放但未命中和实际回避分开看。"
    )
    b += links(
        [
            (h / "results.json", "留出结果"),
            (h / "selected.json", "冻结选择"),
            (LOG / "dash/impulse01", "冲刺回执"),
            (LOG / "air/arc01", "净空样本"),
            (LOG / "line/distance01/summary.csv", "距离与时机"),
            (ROOT / "docs/Chapter1-equipment.md", "装备选择依据"),
        ]
    )
    b += para(
        '装备评分使用公开资料作为候选先验，包括 <a href="https://steamcommunity.com/sharedfiles/filedetails/?id=3127540881">Steam 社区装备整理</a> 和 <a href="https://store.steampowered.com/news/posts/?appgroupname=Skul%3A+The+Hero+Slayer&amp;appids=1147560&amp;enddate=1656290484&amp;feed=steam_community_announcements">开发者改动记录</a>。条目对应关系未经逐件验证，计分只读取真实回执。'
    )
    b += block("04", "各版的动作路径")
    active = []
    for q, v, items in sheets:
        if q["kind"] == "boss-dev":
            continue
        active.append(
            [
                esc(q["name"]),
                esc(q.get("development_recheck") or "新分配"),
                esc(controls(q)),
                esc(q["signature"][:16]),
                a(lockfile(q["name"]), "冻结清单"),
            ]
        )
    b += (
        "<details><summary>展开版本指纹与启用模块</summary>"
        + table(["批次", "来源", "额外开关", "封存摘要", "清单"], active)
        + "</details>"
    )
    return b


def encounter_review():
    root = LOG / "boss" / "practice01"
    evidence = csvread(root / "boss.csv")
    groups = []
    for kind in ("observe", "spacing", "dodge", "offense"):
        rows = [v for v in evidence if v["role"] == kind]
        if not rows:
            continue
        groups.append(
            [
                dict(observe="仅观察", spacing="站位", dodge="主动回避", offense="完整输出")[kind],
                len(rows),
                sum(bool(x["phase2"]) for x in rows),
                sum(int(x["kill"]) for x in rows),
                sum(bool(x["control"]) for x in rows),
                sum(float(x["loss"]) for x in rows),
                sum(float(x["heal"]) for x in rows),
            ]
        )
    return (
        block("04", "关底树人专项")
        + para(
            "用实际可见受击框位移和当前弹道决定站位、跳起攻击与保留冲刺。前期出现过打完首段后同一实体回血、开箱后卡在门前以及重复交互触发异常章节标志。出现异常时立即停止，没有把异常计为通关。"
        )
        + table(
            ["练习控制", "局数", "进入第二阶段", "回看确认击杀", "过章输入回执", "实扣", "恢复"],
            groups,
        )
        + para(
            "这一表是早期专项的逐帧事后复核，保留当时每次测试的原始结论。boss03 当时尚未正确识别生命重置，回看原始两段和引擎事件确认了一次击杀。boss07 两次练习均完成击杀与下一章输入响应。以上结果全部排除在自然开局通关数之外。"
        )
        + links(
            [
                (root / "boss.csv", "逐局回看"),
                (LOG / "replay/tree07.html", "专项回放"),
                (LOG / "results/boss03/measured-phases-after.json", "早期复核"),
            ]
        )
    )


def event_link(page, ix, tick, label):
    if not page.exists() or tick is None:
        return esc(label)
    from publish import route

    return f'<a href="{route(page)}#run={ix}&amp;tick={int(tick)}" title="定位到第 {int(tick)} 帧">{esc(label)}</a>'


def winning_evidence(sheets):
    # A chapter counter is corroborated by the actor death and the usable entry.
    # Practice successes are deliberately excluded from these links.
    only = [(q, v, x) for q, v, r in sheets if v["version"] != "boss-dev" for x in r if x["full"]]
    if not only:
        return ""
    first = only[0][2]
    intro = block("00", "从自然开局到确认控制")
    intro += para(
        "首胜的关键帧直接链接到完整遥测回放。回放来自本机每帧观测和实际游戏回执，显示几何简图。可在回放顶部按房间跳转，在右侧选择具体事件。开发首胜记录和正式确认分开计分。"
    )
    page = LOG / "replay/chronicle.html"
    w = read(LOG / "diagnosis/chap16/first/witness.json")
    assert only[0][1]["name"] == w["name"] and first["id"] == w["id"]
    phases = first["phases"]
    route = [
        (0, "开局", "零天赋，100 HP"),
        (phases["0"], "见到树人", "第一生命池"),
        (phases["1"], "第二阶段", "同一实体恢复生命"),
        (w["victory"], "击杀确认", "死亡与计数一致"),
        (w["chest"][0], "章末奖励", "开箱回执"),
        (w["gate"][-1], "离开章节", "门口交互"),
        (w["chapter"], "下一章", "入口场景已加载"),
        (w["control"]["t"], "末次输入", "同向位移后停止"),
    ]
    intro += (
        '<div class="checkpoints">'
        + "".join(
            "<section><small>第 "
            + number(t)
            + " 帧</small><b>"
            + event_link(page, 0, t, l)
            + "</b><small>"
            + esc(h)
            + "</small></section>"
            for t, l, h in route
        )
        + "</div>"
    )
    intro += para(
        f"从第一章到下一章入口，首胜有 {w['rooms']} 个第一章场景，{number(w['decisions'])} 次决策，{number(w['frames'])} 帧。树人两阶段的实际输出为 {number(first['phase_damage']['0'])} 和 {number(first['phase_damage']['1'])}。最后一次方向输入位移 {w['control']['dx']:.6f}，后续没有操作。全程扣血 {number(w['loss'])}，恢复 {number(w['restored'])}，护盾吸收 {number(w['shield'])}。练习、失败、重测的数据不在这组数值内。"
    )
    intro += links(
        [
            (LOG / "champions/chap16/handover.json", "首胜冻结参数和时间预算"),
            (LOG / "diagnosis/chap16/first/witness.json", "首胜原始事件索引"),
            (LOG / "runs/chap16/0002.jsonl.gz", "首胜逐帧原始流"),
            (page, "首胜与关底死亡对照"),
            (LOG / "replay/passage.html", "低顶平台前后对照"),
            (LOG / "champions/witness-all.json", "全部通关局复核"),
            (LOG / "cohorts/final/starts.csv", "所有分配"),
        ]
    )
    finals = [(q, v, r) for q, v, r in sheets if q["kind"] == "chapter-eval"]
    if not finals:
        return intro
    data = []
    for q, v, r in finals:
        name = q["name"]
        file = LOG / "replay" / ("final.html" if name == finals[-1][1]["name"] else name + ".html")
        fixed = LOG / "replay" / (name + "-net.html")
        if fixed.exists():
            file = fixed
        roster = read(file.with_suffix(".json"))["runs"] if file.exists() else []
        by_id = {(a["batch"], a["index"]): i for i, a in enumerate(roster)}
        for sample in r:
            if not sample["boss"]:
                continue
            ix = by_id.get((name, sample["id"]))

            def hit(t):
                if t is None:
                    return "—"
                return event_link(file, ix, t, number(t)) if ix is not None else number(t)

            room = next((h for h in sample["rooms"] if h["boss"]), {})
            data.append(
                [
                    esc(name),
                    sample["id"],
                    number(room.get("start_hp")),
                    hit(sample["boss_first"]),
                    hit(sample["phases"].get("1")),
                    number(sample["damage_to_boss"]),
                    hit(sample["boss_count_event"]),
                    hit(sample["chapter_change"]),
                    hit(sample["response"]),
                    "完成" if sample["full"] else esc(sample["status"]),
                ]
            )
    if data:
        intro += block("01", "所有正式到达关底的开局")
        intro += table(
            [
                "批次",
                "编号",
                "入场 HP",
                "关底帧",
                "第二阶段",
                "有效输出",
                "终结帧",
                "章变更",
                "可控帧",
                "结果",
            ],
            data,
        )
    return intro


def interpretation(sheets):
    finalrows = [(q, v, r) for q, v, r in sheets if q["kind"] == "chapter-eval"]
    if not finalrows:
        return ""
    firstq, firstv, firstr = finalrows[0]
    q, v, r = finalrows[-1]
    failures = Counter(t["status"] for t in r if not t["full"])
    issues = Counter()
    for t in r:
        if t["full"]:
            continue
        last = (t.get("rooms") or [{}])[-1]
        reason = (
            "技术记录不完整"
            if t["status"] == "technical"
            else "树人战或结算"
            if t["boss"]
            else "中段冒险家"
            if last.get("mid")
            else "战斗或移动超时"
            if "timeout" in t["status"]
            else "沿途承伤"
            if t["status"] == "dead"
            else "其他"
        )
        issues[reason] += 1
    text = para(
        f"首个冻结批次 {esc(firstv['name'])} 完整通关 {rate(firstv['full'], firstv['total'])}。最后一批 {esc(v['name'])} 计入 {v['total']} 个分配，完整通关 {v['full']} 局，覆盖 {v['unique']} 条实测成功路线。失败终态按阶段归类为 "
        + ("、".join(f"{k} {c} 局" for k, c in issues.most_common()) or "无")
        + "。"
    )
    text += para(
        "输入来自运行时遥测及玩家已经看到的交互信息。现有深度策略处理局部战斗动作，飞行动作网络给出候选。图搜索、目标价值判断、紧急防御、对话商店、资源确认以及关底分阶段策略包含人工逻辑。整个系统可以独立闭环执行，当前数据不足以支持端到端学习或高胜率的说法。"
    )
    text += para(
        "高层地图的主要剩余风险是隐藏通路、弹跳后不知道下一处支撑，以及临近多个攻击时把连续冲刺用于次要追击。下一轮应先在全新第一章起点扩大样本，固定版本比较，并依据新采集的失败片段校准落脚和连续回避。对不同装备组合分别验证收益与时序偏移。没有为第二章安排任务。"
    )
    return text
