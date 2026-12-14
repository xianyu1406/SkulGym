"""Act-level retrospective, including failures and same-seed comparisons."""

from basech import *
from publish import para, links, a, rate, table, block, esc, number
from progression import event_link


def casefile(root, v):
    name = v["name"]
    for title in [name + "-net", name, "final"]:
        q = root / (title + ".json")
        if not q.exists():
            continue
        trials = read(q)["runs"]
        if all(entry["batch"] == name for entry in trials):
            return q.with_suffix(".html"), {e["index"]: i for i, e in enumerate(trials)}
    return root / (name + ".html"), {}


def failures(sheets):
    group = [(q, v, rows) for q, v, rows in sheets if q["kind"] == "chapter-eval"]
    if not group:
        return ""
    text = block("01", "从每一个失败回到原始帧")
    text += para(
        "死亡样本优先定位最后一间房内累计扣血最高的来源，在它第一次造成损失前 36 帧打开回放。超时样本定位到最后一段失去推进的观察窗口。这个索引用于寻找可以改变的决策，不表示该帧可以保证脱险。未绑定来源保留原始身份，不按距离强行归给最近敌人。"
    )
    for q, v, rows in group:
        k = v["name"]
        path = LOG / "exchanges" / k
        if not (path / "trials.csv").is_file():
            continue
        raw = csvread(path / "trials.csv")
        file, idx = casefile(LOG / "replay", v)
        data = []
        states = Counter()
        for c in csvread(path / "damage.csv"):
            states[c["context"]] += float(c["loss"])
        for row in raw:
            if row["complete"] == "1":
                continue
            i = int(row["id"])
            start = int(row.get("dominant_window") or "0")
            item = event_link(file, idx[i], start, number(start)) if i in idx else "—"
            v0 = rows[i]
            phrase = row["reason"]
            if v0["status"] == "technical":
                phrase = "技术记录异常"
            data.append(
                [
                    i,
                    esc(phrase),
                    esc(row.get("last_scene") or "未加载"),
                    item,
                    number(v0.get("frames")),
                    number(v0.get("loss")),
                    number(v0.get("heal")),
                    number(v0.get("shield")),
                    number(row.get("repeats")),
                    number(v0.get("hp")),
                ]
            )
        if data:
            text += f"<h3>{esc(k)}　失败 {len(data)}/{len(raw)}</h3>"
            text += table(
                [
                    "编号",
                    "结束时情况",
                    "最后场景",
                    "定位帧",
                    "全局帧数",
                    "实扣",
                    "恢复",
                    "护盾吸收",
                    "同源重复损失",
                    "末帧 HP",
                ],
                data,
            )
        text += para(
            "包括成功和失败，全组可归属的损伤窗口统计为 "
            + "，".join(f"{esc(k)} {number(y)} HP" for k, y in states.most_common() if y > 0)
            + "。时间窗内冲刺曾经可用，只能说明存在评估选项，不能推断这些伤害一定能规避。"
        )
        text += links(
            [
                (file, "该批回放"),
                (path / "trials.csv", "每局诊断"),
                (path / "damage.csv", "所有接触回执"),
                (path / "intervals.csv", "末段与候选窗口"),
                (LOG / "results" / k / "chapters.csv", "原始独立计分"),
                (LOG / "outgoing" / k / "corrections.json", "目标扣血复核"),
            ]
        )
    text += block("02", "修复后的同起点开发复测")
    text += para(
        "首个十局在失败后全部转入开发。可见奖励和装备对话会竞争按键，水平移动会打断起跳准备。修复时识别当前提示的对象身份，并用墙面连续高度、可用冲刺和真实起跳点重新评估跳跃。对重复受伤和已知穿行口增加检查。原分配永远保留在旧批分母中。新一轮正式确认必须重新抽取未使用过的开局。"
    )
    runs = []
    for q, v, rows in sheets:
        tested = LOG / "pairs" / q["name"]
        if not (tested / "report.json").is_file():
            continue
        d = read(tested / "report.json")
        runs.append(
            [
                esc(d["previous"]) + " → " + esc(d["now"]),
                d["n"],
                d["initial_equal"],
                d["observed_change_no_later_than_input"],
                d["advances"],
                d["regressions"],
                d["ties"],
                d["previous_success"],
                d["current_success"],
                a(tested / "correspondence.csv", "逐局"),
            ]
        )
    if runs:
        text += table(
            [
                "首次与重测",
                "配对",
                "初态相符",
                "按键分歧前已有观测差异",
                "多过房",
                "少过房",
                "持平",
                "原通关",
                "复测通关",
                "对照",
            ],
            runs,
        )
        text += para(
            "初态签名使用量化后的角色、敌人、交互对象及可见射线，排除跨进程的实例号和全局时钟。按键不同之前或当下出现的观察差异单列。引擎加载时机和后续掉落会变化，配对不等于逐帧完全相同的环境，不能把全部差额归因于一次算法修改。"
        )
    return text


def integrity():
    root = LOG / "integrity/final"
    f = root / "manifest.json"
    if not f.exists():
        return ""
    receipt = read(f)
    rows = csvread(root / "groups.csv")
    shown = [
        r
        for r in rows
        if r["scope"] == "gate" or r["scope"] == "chapter-eval" or r["name"] == "chap16"
    ]
    s = block("03", "版本、清理与执行成本")
    s += para(
        f"预登记 {receipt['batches']} 批，包含只读取起点布局的调查。核对 {receipt['checked']} 次隔离启动，正式存档文件指纹一致，所有会话均返回临时组件清理与进程关闭回执。版本 {esc(', '.join(receipt['releases']))}，构建 {esc(', '.join(receipt['builds']))}。"
    )
    s += table(
        [
            "批次",
            "全部分配",
            "有完整计时",
            "技术异常",
            "实测推进帧",
            "用时（秒）",
            "实机帧/秒",
            "注册 SHA 前 16 位",
        ],
        [
            [
                r["name"],
                r["allocated"],
                r["timed"],
                r["technical"],
                number(r["ticks"]),
                number(r["observation_seconds"]),
                number(r["rate"]),
                r["lock"][:16],
            ]
            for r in shown
        ],
    )
    s += para(
        "实机速率以能够完整计时的尝试为分母，按累计帧数除以累计墙钟秒数计算，包含每局初始化和通信。启动器和离线复算时间不计入。技术异常仍计入整组验收分母。高负载 GPU 训练与客户端错峰。"
    )
    s += links(
        [
            (root / "groups.csv", "执行分组"),
            (root / "sessions.csv", "清理记录"),
            (f, "验证摘要"),
            (LOG / "logs/verifyrisk01.txt", "接触网络独立重算"),
            (ROOT / "docs/Chapter1-log.md", "实测过程"),
        ]
    )
    return s


def handoffs(sheets):
    b = block("04", "从交互输入核到装备入账")
    b += para(
        "旧评分器先检查背包，再更新该帧交互时间。在一次开发复测中它把真实的同帧购物判为来源未知。补充检查要求实际按下交互键、客户端接收、唯一对应的商品名称与背包变化相符，并把金币变化单独列出。仍按原判保留失败，不用补充证据把已拒绝样本补为成功。"
    )
    b += para(
        "实测案例来自 chap17 编号 6 的第 21,786 帧。金币 1,669 → 889，当前交互提示和入账物品均为 MagesNecklace。该局确实执行了下一章方向响应，但未进入合格分子。另一次开局中同一实体死亡时首领计数从 0 变成 2，按唯一实体、生命结算及死亡事件只计一次。"
    )
    b += links(
        [
            (BASE / "invoice.py", "逐笔交易复核"),
            (LOG / "champions/invoices-first.csv", "首胜与首次盲测"),
            (LOG / "champions/invoices-dev17.csv", "复测交易"),
            (LOG / "champions/invoices-audit.csv", "全部确认组交易"),
            (LOG / "replay/repaired17.html", "开发过章对照"),
        ]
    )
    home = LOG / "boss" / "chapters"
    file = home / "encounters.csv"
    if file.exists():
        lines = csvread(file)
        official = {v["name"] for q, v, r in sheets if q["kind"] == "chapter-eval"}
        selected = [
            r
            for r in lines
            if r["batch"] in official
            or (r["batch"], r["id"]) in (("chap16", "0"), ("chap16", "2"), ("chap17", "7"))
        ]
        b += block("05", "树人战中的损失和战后恢复")
        b += para(
            "单独列出两个低血量开发案例。chap16 编号 0 以 1 HP 进入关底，未能存活。chap17 编号 7 以 2 HP 进入战斗，终结时仍为 2 HP，随后结算才恢复 70 HP。即时保护和生命恢复分开核对。其他正式到达关底的局也完整列出。"
        )
        b += table(
            [
                "批次",
                "编号",
                "入场",
                "第一阶段实扣",
                "第二阶段实扣",
                "护盾吸收",
                "战中恢复",
                "击杀或终止时",
                "结算后",
                "首领计数增量",
                "完整过章",
            ],
            [
                [
                    r["batch"],
                    r["id"],
                    number(r["entered"]),
                    number(r["loss1"]),
                    number(r["loss2"]) if r["phase2"] else "未到达",
                    number(r["absorbed"]),
                    number(r["heal"]),
                    number(r["end_of_fight"]),
                    number(r["last_hp"]),
                    number(r["counter_increment"]),
                    "通过" if r["eligible"] == "True" else "未通过",
                ]
                for r in selected
            ],
        )
        b += links(
            [
                (file, "所有到达局"),
                (home / "contacts.csv", "防御与受击"),
                (home / "poses.csv.gz", "时序与可见框"),
            ]
        )
    diagnostic = LOG / "logs/blackout17.txt"
    if diagnostic.exists():
        info = json.loads(diagnostic.read_text(encoding="utf-8-sig").strip())
        b += block("06", "决策对试次信息与实体编号的敏感性")
        b += para(
            f"仅在独立的离线实例中，对 chap17 的一条已结束轨迹去掉种子、未来路线字段和出口类型，替换 {info['distinct_hidden_names']} 个场景名称，保留开局与章节切换的有效性检查。玩家和敌人的实例编号以及受击事件来源均作一致的一对一映射。{number(info['frames'])} 帧按键、{number(info['decisions'])} 次决策以及 {number(info['targets'])} 个目标绑定与原运行相符。这是单条既有轨迹上的信息依赖检查，不增加胜局，也不证明所有陌生地图都能通过。"
        )
        b += links([(diagnostic, "逐帧一致性结论"), (BASE / "blackout.py", "离线敏感性检查")])
    return b


def final_summary(sheets):
    finalset = [(q, v, r) for q, v, r in sheets if q["kind"] == "chapter-eval"]
    if not finalset:
        return ""
    meta, verdict, records = finalset[-1]
    root = LOG / "replay"
    page, idx = casefile(root, verdict)
    org = finalset[0][1]
    labels = []
    for q in records:
        i = q["id"]
        typ = "win" if q["full"] else "dead" if q["dead"] else "halt"
        name = (
            "通关"
            if q["full"]
            else "死亡"
            if q["dead"]
            else "超时"
            if "timeout" in q["status"]
            else "待核"
        )
        t = q["boss_first"] if q["full"] else max(0, q["frames"] - 420)
        title = event_link(page, idx[i], t, name) if i in idx else name
        labels.append(
            '<div class="session '
            + typ
            + '"><small>编号 '
            + str(i)
            + "</small><b>"
            + title
            + "</b><small>"
            + number(q.get("hp"), 1)
            + " HP</small></div>"
        )
    panel = '<div class="trialboard">' + "".join(labels) + "</div>"
    a, b = org["full"], verdict["full"]
    peak = sum(q.get("boss", False) for q in records)
    middle = sum(bool(q.get("mid_clear")) for q in records)
    assert peak == verdict["boss"]
    total = sum(int(q["frames"]) for q in records)
    p = para(
        f"最后一批从 10 个事先登记的新开局完整记录了 {number(total)} 个推进帧。其中 {middle} 局通过中段，{peak} 局到达树人，{b} 局完成整章。点击下面的结果可跳到该局关底入口或失败前的观察窗口。卡片上的 HP 是末帧值，超时仍算失败。"
    )
    if len(finalset) > 1:
        p += para(
            f"首次独立确认 {a}/10，最后一次 {b}/10。两组差 {b - a} 个胜局，使用不同的未见起点。首批十局全部保留，在转入开发之后没有再参加盲测。不同批次的路线、装备和时序不同，不能从这两次十局估算单个改动的因果效果。"
        )
    return p + panel


def validation_links():
    root = LOG / "logs"
    pol = root / "all-policy.txt"
    suite = root / "regression-final.txt"
    if not pol.exists() or not suite.exists():
        return ""
    text = pol.read_text("utf-8-sig")
    jobs = [json.loads(s) for s in text.splitlines() if s.startswith('{"name"')]
    timed = sum(j.get("verified", 0) for j in jobs)
    frames = sum(j.get("ticks", 0) for j in jobs)
    steps = sum(j.get("choices", 0) for j in jobs)
    skipped = sum(j.get("exceptions", 0) for j in jobs)
    assert "passed. policy" in text
    portable = [
        json.loads(s)
        for s in (root / "portable-all-official.txt").read_text("utf-8-sig").splitlines()
        if s.startswith("{")
    ]
    assert "413 passed" in suite.read_text("utf-8-sig")
    summary = block("01", "独立复算和回归")
    summary += para(
        f"冻结控制器逐帧复算了 {timed} 次完整尝试、{number(frames)} 帧和 {number(steps)} 次决策。另有 {skipped} 次技术失败，保留在原分母中。992 次只调查起点的加载另算。两套独立解压的推理包分别核对各自的正式胜局，累计 {len(portable)} 局，{number(sum(m['frames'] for m in portable))} 帧和 {number(sum(m['decisions'] for m in portable))} 次决策。"
    )
    summary += para(
        "完整回归通过 413 项测试，覆盖 CPU、CUDA、Rust 差分和章节判定。初次完整测试有一条 cuBLASLt 工作空间限制提示。单独放大临时工作空间后，两项对应的策略测试复跑通过，训练权重和确认数据没有改写。V5.6 的完整 CUDA 复算在隔离解压副本执行。"
    )
    summary += links(
        [
            (root / "all-policy.txt", "全批按键回执"),
            (root / "all-history.txt", "原始 38 帧"),
            (root / "portable-all-official.txt", "精简包复算"),
            (root / "regression-final.txt", "完整回归日志"),
            (root / "cuda-workspace-check.txt", "CUDA 复跑"),
            (root / "verify-v56-all.txt", "V5.6 全量检查"),
            (LOG / "delivery.json", "交付摘要"),
            (ROOT / "REPRODUCE-Chapter1.md", "操作与命令"),
        ]
    )
    return summary
