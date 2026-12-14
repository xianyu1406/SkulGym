"""Additional summary tables. Every figure is explicitly tied to a locked episode."""

from basech import *
from metrics import measurements, TYPE, LABELS


def gate_story(names):
    from publish import block, table, number, rate, links, para

    if not names:
        return ""
    charts = ""
    for n in names:
        root = LOG / "figures" / n
        if (root / "gate.svg").exists():
            charts += (root / "gate.svg").read_text("utf8")
    _, gains, exposure, runtime, issues = measurements(names)
    output = charts
    output += block("01", "实际扣血转移到别处了吗")
    output += para(
        "以下列出同一批完整分配的合计。每个单元格依次是旧 A 与候选。未绑定来源不等于某种已知敌人，同源关联仅限本房。本组有更多完整接战时，累计扣血和通关数应一起读。"
    )
    pairs = lambda z, k: number(z[k + "0"]) + " / " + number(z[k + "1"])
    output += table(
        [
            "批次",
            "项目",
            "完成",
            "死亡",
            "实际扣血",
            "恢复",
            "护盾",
            "重复扣血",
            "未绑定重复",
            "下降时未绑定",
            "击杀",
        ],
        [
            [
                v["batch"],
                LABELS[v["group"]],
                *[
                    pairs(v, k)
                    for k in (
                        "success",
                        "death",
                        "loss",
                        "heal",
                        "shield",
                        "repeat",
                        "repeat_unbound",
                        "fall",
                        "kills",
                    )
                ],
            ]
            for v in gains
            if v["group"] != "loop"
        ],
    )
    output += block("02", "新开局与布局暴露")
    output += para(
        "登记前冻结布局顺序，先排除以前参与本轮开发作战和先前盲测已使用的房型。再优先取没有交接控制暴露的房型。观察入房不等于作战。交接仅用于验证可控，脚本核对此前是否存在其他任务或伤害输出。"
    )
    output += table(
        [
            "批次",
            "房型",
            "通过",
            "独立种子",
            "起始签名数",
            "敌群首帧签名数",
            "本轮此前作战",
            "仅交接次数",
            "交接帧",
            "历史记录出现",
        ],
        [
            [
                v["batch"],
                v["family"].split("(")[0],
                rate(v["passes"], v["n"]),
                v["unique_seeds"],
                v["initial"],
                v["first_foes"],
                v["overlap"],
                v["handoff"],
                v["frames"],
                "有" if v["prior"] else "未检出",
            ]
            for v in exposure
        ],
    )
    output += links([(LOG / "exposure" / (n + ".json"), n + " 逐次检索") for n in names])
    return output


def failures(names):
    from publish import block, table, number, links, para

    if not names:
        return ""
    pairs = ""
    for lab in ("vertical", "lower"):
        for nm in dict.fromkeys([names[0], names[-1]]):
            p = LOG / "figures" / nm / (lab + ".svg")
            if p.exists():
                pairs += p.read_text("utf8")
    out = block("03", "同种子完整足底轨迹") + pairs
    _, _, _, runtime, issues = measurements(names)
    out += block("04", "未通过分配的主要现象")
    out += para(
        "故障分类是基于轨迹的事后诊断标签。长停滞仍按 480 帧定义。局部循环另考虑末段位移、实际净位移与接地单元数量。主要未绑定只说明事件来源，不能证明具体机关种类。"
    )
    out += table(
        ["批次", "控制器", "主要现象", "次数", "记录编号"],
        [[q["batch"], q["arm"], q["category"], q["n"], q["examples"]] for q in issues],
    )
    out += links(
        [(LOG / "faults" / n / "failure-index.csv", n + " 失败窗口") for n in names]
        + [(LOG / "comparison" / n / "first-change.csv", n + " 配对首次分歧") for n in names]
        + [(LOG / "comparison" / n / "settlement.csv", n + " 资源异常") for n in names]
    )
    out += block("05", "采集开销")
    out += table(
        [
            "批次",
            "分配",
            "总帧数",
            "会话用时（秒）",
            "端到端帧/秒",
            "每局秒数中位",
            "压缩轨迹 MiB",
            "退出与隔离",
        ],
        [
            [
                q["batch"],
                q["n"],
                number(q["ticks"]),
                number(q["seconds"]),
                number(q["frames_per_second"]),
                number(q["median_episode_seconds"]),
                number(q["recorded_bytes"] / 2**20),
                "正常" if q["clean"] else "异常",
            ]
            for q in runtime
        ],
    )
    return out


def guard():
    from publish import block, table, number, links, para

    out = block("03", "模型、导航与安全仲裁分别做了什么")
    out += para(
        "path 保留局部网络和投掷，增加前向通行判断、连续下穿、备用路径及确认到账。pathguard 额外使用从可见动画与真实受伤时相估出的预警，并核对冲刺终点和动作可用性。新增防御层是数据标定后的显式仲裁。仅通过同批同起点的对照评估其效果。"
    )
    results = []
    extra = []
    for path in sorted((LOG / "diagnosis").glob("*/evasion/report.json")):
        for arm, v in read(path).items():
            results.append(
                [
                    path.parents[1].name,
                    arm,
                    *[
                        number(v[k])
                        for k in (
                            "n",
                            "triggers",
                            "started",
                            "evaded_event_window",
                            "hp_loss_window",
                            "complete90",
                            "no_loss_and_progress",
                            "hp",
                            "skill_out",
                        )
                    ],
                ]
            )
        extra.append((path.parent / "exchanges.csv", path.parents[1].name + " 逐次干预"))
    out += table(
        [
            "批次",
            "控制器",
            "分配",
            "预警冲刺",
            "实际启动",
            "13 帧有回避",
            "13 帧有扣血",
            "完整 90 帧",
            "无损且有输出",
            "全局扣血",
            "技能输出",
        ],
        results,
    )
    out += para(
        "事件窗允许重叠。出现回避回执和 90 帧后继续输出是不同检验，不能相加。使用预警后玩家位置、敌人的后续行动也会变化，不能把单次未扣血直接认作反事实收益。"
    ) + links(extra)
    d = LOG / "transfer" / "local01"
    if (d / "summary.csv").exists():
        out += table(
            [
                "批次",
                "策略",
                "请求",
                "预期落点",
                "后续 90 帧齐全",
                "无损并推进",
                "后效不足",
                "有过触顶",
                "有过侧碰",
            ],
            [
                [
                    u["phase"],
                    u["policy"],
                    *[
                        u[k]
                        for k in (
                            "requests",
                            "landed",
                            "eligible",
                            "safe_go",
                            "short",
                            "ceiling",
                            "wall",
                        )
                    ],
                ]
                for u in csvread(d / "summary.csv")
            ],
        )
        out += links(
            [
                (d / "scenarios.jsonl.gz", "分离输入和后验标签的局部样本"),
                (d / "landings.csv", "落脚与受伤量"),
                (d / "skill.csv", "技能事件"),
            ]
        )
    return out
