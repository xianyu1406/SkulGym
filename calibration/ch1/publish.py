"""Offline report; all rates are calculated from archived, complete batches."""

from basech import *
from panels import *
from html import escape
from statistics import mean
from urllib.parse import quote


def esc(v):
    return escape(str(v))


def route(p):
    k = Path(p)
    if not k.is_absolute():
        k = ROOT / k
    assert k.exists(), k
    return quote(k.relative_to(ROOT.parent).as_posix(), safe="/.-_")


def a(path, title):
    return f'<a href="{route(path)}">{esc(title)}</a>'


def number(x, p=2):
    if x in (None, ""):
        return "—"
    try:
        y = float(x)
    except ValueError:
        return esc(x)
    if y.is_integer():
        return f"{int(y):,}"
    return f"{y:.{p}f}"


def rate(n, d):
    return f"{number(n)}/{number(d)}" if d else "未执行"


def table(headers, data):
    if not data:
        return '<p class="muted">暂无满足该口径的完整批次。</p>'
    return (
        '<div class="sc"><table><thead><tr>'
        + "".join("<th>" + esc(c) + "</th>" for c in headers)
        + "</tr></thead><tbody>"
        + "".join("<tr>" + "".join("<td>" + str(c) + "</td>" for c in r) + "</tr>" for r in data)
        + "</tbody></table></div>"
    )


def para(x):
    return "<p>" + x + "</p>"


def links(items):
    return (
        '<div class="links">'
        + " ".join(a(path, desc) for path, desc in items if Path(path).exists())
        + "</div>"
    )


def block(h, title):
    return f"<h3><span>{esc(h)}</span>{esc(title)}</h3>"


def plot(training):
    colors = ["#016e61", "#cc622c", "#5060ae"]
    out = '<svg viewBox="0 0 750 258" role="img" aria-label="开发验证集的局部落地率"><rect width="750" height="258" rx="8" fill="#f5f8f9"/>'
    lo = min(float(row["reach"]) for run in training for row in run[1]) - 0.02
    hi = max(float(row["reach"]) for run in training for row in run[1]) + 0.012
    for j in range(5):
        y = 37 + j * 42
        score = hi - j * (hi - lo) / 4
        out += f'<text x="4" y="{y + 5}" font-size="12">{score * 100:.1f}%</text><path d="M52 {y}h677" stroke="#d4e2e5"/>'
    for x in range(0, 101, 20):
        out += f'<text x="{52 + x * 6.68}" y="226" font-size="12" text-anchor="middle">{x}</text>'
    for j, (seed, run) in enumerate(training):
        clr = colors[j % 3]
        coords = " ".join(
            f"{52 + float(q['epoch']) * 6.68:.2f},{37 + 168 * (hi - float(q['reach'])) / (hi - lo):.2f}"
            for q in run
        )
        out += f'<text x="{78 + j * 196}" y="20" fill="{clr}" font-size="13">训练种子 {seed}</text><polyline fill="none" points="{coords}" stroke="{clr}" stroke-width="2.8"/>'
    return out + '<text x="360" y="247" font-size="12">训练轮次</text></svg>'


def training():
    home = LOG / "learn/flight01"
    score = read(home / "done.json")
    search = read(home / "search.json")["performance"]
    rows = []
    curves = []
    extra = []
    for k, record in score["controllers"].items():
        label = {
            "one_rule": "开发集最佳单一规则",
            "two_jumps_only": "仅使用两次跳跃",
            "search_upper_bound": "逐布局重搜参照",
        }.get(k, "MLP " + k)
        if k.isnumeric():
            d = home / ("train-" + k)
            info = read(d / "record.json")
            curves.append((k, csvread(d / "epochs.csv")))
            extra.extend([(d / "epochs.csv", "曲线 " + k), (d / "best.npz", "权重 " + k)])
            if int(k) == score["best"]["seed"]:
                label += "（入选）"
        rows.append(
            [
                label,
                record["n"],
                f"{record['reach']:.2%}",
                f"{record['p_all']:.2%}",
                f"{record['exposure']:.2%}",
            ]
        )
    return (
        para(
            "使用实测跳跃初速度、重力、冲刺位移曲线和动作资源，建立局部缺口、接收平台和净空模型。先划分基础几何参数，再为每种地形施加 12 组共享扰动。每条策略根据当前高度、速度、距离和剩余动作选择按键。在线控制没有固定 TAS 操作串。"
        )
        + para(
            f"本机 GPU 批量执行 {search['layouts']:,} 种局部几何与 {search['branches']:,} 条反馈分支。132 步张量计算包含扰动、落点和危险邻域分析。同步计时 {search['elapsed']:.3f} 秒，约 {search['rate']:,.0f} 条局部分支/秒。PyTorch 分配峰值 {search['peak_mib']:.2f} MiB，CPU 进程时间 {search['cpu_seconds']:.2f} 秒。未计整机显存。这一速率不能代替真实游戏或完整训练吞吐量。"
        )
        + para(
            "小型 MLP 使用 8 个输入、两层 64 单元隐层和 40 个决策价值输出。在较有把握的到达样本上加入软模仿损失，失败动作不作为正向动作目标。按独立开发验证子集的平均局部效用选择权重。原有冻结的 V5 近战网络继续通过实时观测提供低层建议。"
        )
        + table(["分支", "独立参数组", "落点可达率", "全部扰动均可达", "预测威胁重叠"], rows)
        + plot(curves)
        + para(
            "曲线展示训练期间的开发验证落地率。表中的独立测试参数组没有参与选型。威胁重叠是几何邻域压力情景，不等同真实扣血。只有完整实机分配才能检验通关和生存。"
        )
        + links(
            extra
            + [
                (home / "search.json", "计时"),
                (home / "pick.json", "冻结选择"),
                (home / "config.json", "搜索定义"),
                (LOG / "calibration/roll01/calibration.csv", "运动校准"),
                (LOG / "calibration/roll01/air.csv", "实测落地"),
            ]
        )
    )


def baselines():
    return (
        para(
            "V5.6 原件逐项核过 11,386 个文件。旧 A 冻结为参考。原修复版与 B 的三布局单房分别为 5/15、6/15，留出两房各 1/11。沿用修正的生命账本，分开计算真实扣血、恢复、护盾、致死溢出、上限变化与未解差值。历史误记的 183 HP 由 141 点致死溢出和 42 点护盾吸收组成。"
        )
        + para(
            "本轮沿用实时遥测和游戏输入回执。观测包括当前及已发生的实体、动作、资源、表面、对话与伤害事件。策略不读取测试编号、种子、房型编号、未来路线或后续随机结果。回放是几何和事件重建。"
        )
        + table(
            ["旧场景", "原试次", "决策帧", "实际键掩码", "后 90 帧扣血", "排查方向"],
            [
                [
                    v["family"],
                    v["phase"] + " " + v["case"],
                    v["t"],
                    v["wire"],
                    number(v["loss"]),
                    esc(v["hypothesis"]),
                ]
                for v in csvread(LOG / "initial-windows.csv")
            ],
        )
        + links(
            [
                (LOG / "initial-windows.csv", "原始窗口"),
                (LOG / "baseline.json", "V5.6 原件指纹"),
                (PREV / "history/adjustments.csv", "38 帧核对"),
                (ROOT / "docs/Chapter1-log.md", "研发记录"),
            ]
        )
    )


TAGS = dict(
    historical="旧起点回归",
    loop="07 横移回退",
    fall="避险困难",
    lower="下降困难",
    untrained="单房留出",
    pair="连续两房",
    dev="开发",
    selection="选型",
)


def comparison(rows, primary=False):
    return table(
        [
            "批次",
            "任务",
            "控制器",
            "完成",
            "死亡",
            "超时",
            "技术失败",
            "长停滞",
            "实扣",
            "每作战房",
            "恢复",
            "上限关联",
            "护盾",
            "溢出",
            "重复受伤",
            "成功 HP",
            "失败记零 HP",
            "奖励到账 / 未确认 / 主动跳过",
            "装备保留",
        ],
        [
            [
                esc(v["name"]),
                TAGS.get(v["panel"], v["panel"]),
                esc(v["arm"]),
                rate(v["success"], v["n"]),
                *[
                    number(v.get(k))
                    for k in (
                        "death",
                        "timeout",
                        "technical",
                        "stall",
                        "loss",
                        "mean_loss",
                        "heal",
                        "cap_linked",
                        "shield",
                        "overflow",
                        "repeat",
                        "hp_success",
                        "hp_zero",
                    )
                ],
                "/".join(number(v.get(k)) for k in ("rewards", "miss", "skips")),
                number(v["retained"]),
            ]
            for v in rows
        ],
    )


def paired(names):
    out = []
    for name in names:
        for q in pair_table(name):
            out.append(
                [
                    name,
                    TAGS.get(q["panel"], q["panel"]),
                    q["arm"],
                    q["n"],
                    q["both"],
                    q["none"],
                    q["gain"],
                    q["regress"],
                    q["initial"],
                    q["roster"],
                ]
            )
    return table(
        [
            "批次",
            "任务",
            "候选",
            "同种子对",
            "均通过",
            "均失败",
            "仅候选通过",
            "仅 A 通过",
            "初态签名相同",
            "首个敌群签名相同",
        ],
        out,
    )


def explain():
    return (
        para(
            "先用真实表面和身体接触更新有向平台图，沿已确认连接与探索边界比较不同高度的多步路径。未知落脚点只作假设。失去支撑、出现弹跳、目标改变或已有按键无法执行时，从实时位置和速度重新评估，不把换敌本身当作推进。"
        )
        + para(
            "控制器 A 是旧版基线。probe 为中间落点探针。simple 使用开发集选出的固定反馈策略，learn 由局部网络选择反馈策略，burst 在 learn 的基础上增加合法头骨投掷。三个新分支均保留近战网络和人工选路、防御、领奖与过门规则。开发批次之间有代码迭代，只有同批次的对照适合直接比较。"
        )
        + para(
            "单房预算每房 3,800 个操作时钟，已发出的过门操作可另用 460 帧加载、200 帧控制恢复。结束帧可能超过 3,800。换房要求波次结束、有效零敌、真实门提示、按键、加载和连续 10 帧可控，包含同向位移回执。两房从第一次分配计分，第二房须对实际敌人造成可归属伤害，第三房恢复控制。停滞为 480 帧无进展。"
        )
        + para(
            "实扣与恢复均按帧内生命路径累计。上限关联是正向生命变化的子集，不能再次加总。平均每房只按实际开始作战的房间计，另列所有分配的失败记零 HP。没有通过时成功 HP 栏留空。整批的失败、死亡和超时都保留。"
        )
    )


def gate_table(names):
    rows = []
    requirement = dict(
        historical="至少 5/6，无死亡",
        loop="单列回退",
        fall="至少 4/9，三类均有成功",
        lower="至少 4/9，三类均有成功",
        untrained="至少 9/15，各至少 2/5，完成数不低于 A",
        pair="至少 5/10，三类首房，两类成功，完成与死亡不劣于 A",
    )
    for n in names:
        g = read(LOG / "results" / n / "gate.json")
        for group in requirement:
            v = g[group]
            a0, b = v["baseline"], v["candidate"]
            rows.append(
                [
                    n,
                    TAGS[group],
                    requirement[group],
                    rate(a0["success"], v["n"]),
                    rate(b["success"], v["n"]),
                    number(a0["death"]) + " / " + number(b["death"]),
                    "单列"
                    if group == "loop"
                    else "通过"
                    if v["passed"]
                    else '<strong class="no">未通过</strong>',
                ]
            )
    return table(["冻结批次", "项目", "预登记标准", "A", "候选", "死亡 A / 候选", "结论"], rows)


def guardstudy():
    phases = LOG / "threats/pass01"
    groups = []
    for tag, part in group(csvread(phases / "coverage.csv"), "kind", "clip", "t0"):
        groups.append(
            [
                tag["kind"],
                tag["clip"],
                tag["t0"],
                *[
                    number(sum(float(v[k]) for v in part))
                    for k in ["n", "alerts", "relevant", "covered", "ready", "started", "hp"]
                ],
            ]
        )
    return (
        para(
            "从早期试探和配对实验的原始回执拟合动作阶段，在之前的 21 局开发选型数据上检查覆盖。这里的验证仅与该阶段拟合隔离。空间关联的 Ranged 来源仍保留未绑定状态，无法根据近邻推断确定因果关系。覆盖 HP 是预警对应的实际扣血，不能计作已避免伤害。"
        )
        + table(
            [
                "关联种类",
                "动作",
                "估计时相",
                "接触",
                "预警窗",
                "后续同类接触窗",
                "覆盖接触",
                "可用",
                "实际冲刺",
                "对应 HP",
            ],
            groups,
        )
        + links(
            [
                (phases / "phases.csv", "拟合依据"),
                (phases / "retrospective.csv", "逐次接触"),
                (phases / "coverage.csv", "分局统计"),
            ]
        )
    )


STYLE = """
*{box-sizing:border-box}body{margin:0;background:#f3f6f6;color:#14354a;font:16px/1.85 system-ui,'Microsoft YaHei',sans-serif;font-variant-numeric:tabular-nums}
main{max-width:1360px;margin:auto;padding:28px 36px 60px}header{background:#103444;color:#f6fafb;padding:42px 48px;border-radius:18px}header small{color:#9bd5c3;letter-spacing:.19em;font-weight:700}h1{font-size:34px;line-height:1.4;margin:12px 0}header p{max-width:900px;color:#d4e7ef}
.tags{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}header section{padding:16px 20px;background:#204657;color:#c1d6df;border-radius:10px;font-size:14px}header strong{font-size:27px;display:block;color:white;line-height:1.5}
aside{margin:20px auto 0;position:sticky;top:0;background:#f3f6f6ed;padding:10px 0;z-index:1;display:flex;gap:14px;flex-wrap:wrap;font-size:14px}
article{background:white;padding:23px 36px 30px;margin-top:17px;border:1px solid #dce6e7;border-radius:14px;scroll-margin-top:72px}h2{margin:0 0 15px;color:#104156;font-size:24px}h3{font-size:19px;margin:32px 0 8px}h3 span{font-size:13px;color:#477a70;margin-right:14px}
p{margin:8px auto 15px}a{color:#02685a;text-decoration-thickness:1px;text-underline-offset:4px}a:hover{color:#a04520}header a{color:#98e9d5}aside a{font-weight:600;text-decoration:none;padding:4px 10px;border-radius:5px}aside a:hover{background:#d3e6e1}.links{display:flex;gap:8px 16px;flex-wrap:wrap;font-size:14px;margin:16px 0}
.sc{overflow:auto;margin:14px auto 24px}table{border-collapse:collapse;width:100%;font-size:14px;line-height:1.5}th,td{text-align:left;padding:11px 13px;min-width:80px;border-bottom:1px solid #e1ebee;vertical-align:top}th{background:#163c51;color:white;white-space:nowrap}tr:nth-child(even){background:#f1f7f7}td:first-child{white-space:nowrap;font-weight:650}td:last-child{min-width:120px}code,pre{font-family:Consolas,monospace;font-size:14px}pre{overflow:auto;padding:19px;color:#f7ffff;background:#122f41;border-radius:10px}svg{display:block;margin:20px auto;width:min(100%,860px);color:#225064}.muted,footer{font-size:14px;color:#56717d}.no{color:#ac4316}footer{padding-top:20px}details summary{cursor:pointer;font-weight:600;color:#166c60}
.trialboard{display:grid;grid-template-columns:repeat(10,minmax(0,1fr));gap:7px;margin:16px 0 30px}
.session{padding:10px;border-radius:9px;display:flex;flex-direction:column;min-width:0}.session small{font-size:13px}.session b{font-size:17px}
.session.win{background:#d7f2e9;color:#155342}.session.dead{background:#fde0d7;color:#893610}.session.halt{background:#f9eecf;color:#774b12}
.session a{color:inherit;text-underline-offset:3px}
@media(max-width:1100px){.trialboard{grid-template-columns:repeat(5,1fr)}}@media(max-width:620px){.trialboard{grid-template-columns:repeat(2,1fr)}}
.checkpoints{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:20px 0;background:#fff}
.checkpoints section{border-radius:8px;padding:14px 20px;background:#f1f6f7;border-top:3px solid #107967}
.checkpoints small,.checkpoints b{display:block}.checkpoints small{color:#4e6973;font-size:13px}.checkpoints b{font-size:17px}
header p{margin-left:0;max-width:1120px}
@media(max-width:940px){main{padding:10px 12px}header,article{padding:20px}aside{position:static;gap:3px}h1{font-size:26px}header strong{font-size:22px}.tags{grid-template-columns:repeat(2,1fr)}table{font-size:13px}}
@media print{body{background:white;font-size:10pt}main{padding:0}aside{display:none}header{background:#fff}header,header p,header strong,header section,header small,header a{color:#17374b}article{padding:15px;break-inside:auto}table{font-size:8pt}th,td{padding:4px;min-width:26px}tr,svg{break-inside:avoid}h2,h3{break-after:avoid}}
"""


def layouttable(names):
    rows = joined(names)
    return table(
        [
            "冻结",
            "项目",
            "控制器",
            "房型",
            "完成",
            "死亡",
            "超时",
            "实扣",
            "恢复",
            "护盾",
            "实扣每房",
            "同源重复 HP",
            "历史记录",
            "本轮暴露",
        ],
        [
            [
                z["phase"],
                TAGS.get(z["panel"], z["panel"]),
                z["arm"],
                z["room"].split("(")[0],
                rate(z["success"], z["n"]),
                *[
                    number(z[k])
                    for k in ("death", "timeout", "loss", "heal", "shield", "mean_loss", "repeat")
                ],
                {
                    "earlier control": "旧版作战",
                    "earlier records": "仅查到其他旧记录",
                    "not located in examined earlier logs": "已查日志未出现",
                }[z["history"]],
                {
                    "used for combat": "本轮作战",
                    "control probe only": "交接观察",
                    "not previously controlled": "无本轮控制",
                }[z["chapter_control"]],
            ]
            for z in rows
        ],
    )


def panel_links(names):
    text = ""
    for name in names:
        folder = LOG / "results" / name
        text += links(
            [
                (lockfile(name), name + " 登记"),
                (batch(name) / "session.json", "会话"),
                (folder / "episodes.csv", "逐局"),
                (folder / "rooms.csv", "逐房"),
                (folder / "contacts.csv", "受伤"),
                (folder / "landings.csv", "落脚"),
                (folder / "events.csv", "事件"),
                (folder / "transfer.csv", "过门"),
                (folder / "paired.csv", "配对"),
                (folder / "gate.json", "验收"),
                (folder / "selection.json", "选型"),
            ]
        )
    return text


def report(stamp):
    rows = panel_list()
    tests = [r for r in rows if r["purpose"] == "gate"]
    development = [r for r in rows if r["purpose"] != "gate"]
    gates = list(dict.fromkeys(z["name"] for z in tests))
    devnames = list(dict.fromkeys(z["name"] for z in development))
    status = next((k for k in gates if read(LOG / "results" / k / "gate.json")["passed"]), None)
    outcome_path = LOG / "final.json"
    milestone = LOG / "certificates" / (stamp + ".json")
    decision = (
        read(outcome_path)
        if outcome_path.exists()
        else (read(milestone) if milestone.is_file() else {})
    )
    done = decision.get("qualified", False)
    gate_label = "已通过" if status else "未通过" if gates else "验收中"
    verdict = "达到整章验收线" if done else "整章尚未达标" if status else "第一阶段尚未达标"
    proof = decision.get("report", "正式成绩只计自然开局。正在执行或尚未完成的批次不产生胜率。")
    items = [
        ("第一阶段", gate_label),
        ("正式到达关底 / 整章开局", decision.get("arrival", "等待整批复核")),
        ("正式击杀 / 到达", decision.get("kill", "等待整批复核")),
        ("冻结整章成功 / 开局", decision.get("ratio", "尚未验收")),
    ]
    head = (
        "<header><small>SKULGYM　 /　 CHAPTER 01　 ·　 LOCAL EXPERIMENT</small><h1>"
        + esc(verdict)
        + "</h1>"
        + para(esc(proof))
        + '<div class="tags">'
        + "".join(
            "<section>" + esc(s) + "<strong>" + esc(v) + "</strong></section>" for s, v in items
        )
        + "</div>"
        + links(
            [
                (ROOT / "STATUS.md", "工作状态"),
                (LOG / "TASK.md", "验收要求"),
                (ROOT / "docs/Chapter1-log.md", "开发过程"),
                (ROOT / "REPRODUCE-Chapter1.md", "复算入口"),
                (LOG / "acceptance.csv", "验收表"),
                (ROOT / "docs/Chapter1-runbook.md", "运行说明"),
                (ROOT.parent / "SkulAgent-Chapter1-R2.zip", "冻结推理包"),
                (LOG / "replay/best.html", "首次通关"),
                (LOG / "replay/chronicle.html", "按关键帧定位"),
                (LOG / "replay/final.html", "正式整章回放"),
                (LOG / "cohorts/final/starts.csv", "全部整章尝试"),
                (LOG / "replay/research01.html", "正反例回放"),
            ]
        )
        + "</header>"
    )
    from paper import gate_story, failures, guard

    parts = []

    def add(key, title, body):
        parts.append((key, title, body))

    if decision.get("table"):
        preview = ""
        card = LOG / "acceptance.csv"
        if card.exists():
            source = csvread(card)
            items0 = []
            for r in source:
                a0 = r["参考完成"]
                tot = r["分母"]
                items0.append(
                    [
                        r["项目"],
                        r["分组"],
                        (a0 + "/" + tot) if a0 else "—",
                        r["实际完成"] + "/" + tot,
                        r["死亡"],
                        r["结论"],
                        r["说明"],
                    ]
                )
            preview = table(
                ["项目", "冻结批次", "冻结 A", "候选", "死亡", "结论", "覆盖与说明"], items0
            )
            preview += para(
                "两次正式确认使用不重叠的新开局，分别计算。不同批次经过的房间和装备并不相同，不能把胜局数变化全归于单一算法改动。首个失败批次转入开发后，所有十个起点都不再用于盲测。"
            )
        add("whole", "整章实测", decision.get("visual", "") + preview + decision["table"])
    if decision.get("detail"):
        add("lessons", "逐局复盘", decision["detail"])
    add(
        "gate",
        "第一阶段验收",
        gate_table(gates)
        + gate_story(gates)
        + para(
            "两房从第一房开局算起，首房失败不会被删除。历史旧起点、同布局新种子、本轮未参与开发的房型和真正未见布局分组报告。每一批各自验收，首次失败不会与后续修复合并。"
        )
        + paired(gates)
        + panel_links(gates),
    )
    add(
        "compare",
        "真机对照",
        explain()
        + comparison(tests)
        + block("01", "按房型和来源拆开")
        + layouttable(gates)
        + para(
            "同一种子不能保证后续时序相同。实际布局覆盖按初态签名单独核对。相同房型的多个自然种子不可视为独立的新地图。"
        ),
    )
    add("experiments", "试探与选型", comparison(development) + panel_links(devnames))
    add("motion", "局部运动学习", training() + guard())
    if decision.get("diagnostic"):
        add("chapter_study", "整章实验与消融", decision["diagnostic"])
    add(
        "review",
        "失败与避险",
        baselines() + block("02", "危险时序复核") + guardstudy() + failures(gates),
    )
    files = sorted((LOG / "replay").glob("*.html"))
    summ = []
    for p in files:
        h = read(p.with_suffix(".json"))
        summ.append(
            [
                a(p, p.stem + ("（旧输出口径）" if p.stem == "final01" else "")),
                len(h["runs"]),
                number(sum(v["ticks"] for v in h["runs"])),
                h["sha"][:16],
            ]
        )
    add(
        "evidence",
        "复算与回放",
        decision.get("evidence_tests", "")
        + para(
            "回放文件含真实逐帧状态、事件索引与操作回执，可完全离线查看。图形只表示传感器记录。选择试次后，点击曲线或事件即可检查对应时间。复核脚本从原始数据重建资源与门的证据。"
        )
        + table(["回放", "局数", "物理帧", "SHA256 前 16 位"], summ)
        + links(
            [
                (LOG / "logs/routes01.txt", "历史回归"),
                (LOG / "logs/admission-units.txt", "门槛边界单测"),
                (LOG / "logs/entry-tests01.txt", "入口单测"),
                (BASE / "independent.py", "独立计分"),
                (BASE / "recheck.py", "冻结策略复算"),
                (BASE / "check-monitor.cjs", "回放测试"),
            ]
        ),
    )
    if decision.get("limits"):
        add("limits", "结论与剩余问题", decision["limits"])
    nav = "<aside>" + "".join(f'<a href="#{k}">{name}</a>' for k, name, r in parts) + "</aside>"
    page = (
        '<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>SkulGym · 第一章研究报告</title><style>'
        + STYLE
        + "</style></head><body><main>"
        + head
        + nav
        + "".join(f'<article id="{k}"><h2>{n}</h2>{r}</article>' for k, n, r in parts)
        + "<footer>本地实机与离线实验　·　更新于 "
        + esc(now())
        + "　·　点击原始证据需要旁边的解压目录 SkulGym。</footer></main></body></html>"
    )
    report = ROOT.parent / f"SkulGym-Chapter1-{stamp}.html"
    assert not report.exists()
    report.write_text(page, encoding="utf8")
    print(report, report.stat().st_size, len(parts), "sections", page.count("<table>"), "tables")


if __name__ == "__main__":
    report(sys.argv[1])
