"""Self-contained replay for all live pairs, rendered from geometry and event evidence."""

import json
import csv
from statistics import mean
from common41 import OUT, ROOT, read
from visual import Figure, describe, INK, TEAL, BLUE, AMBER, MUTED
from tables41 import GROUPS, LABELS


def replay(folder, trials, raw, sim, supplement=False):
    source = (ROOT / "calibration/v4/replay.html").read_text(encoding="utf8")
    samples = []
    for r, g in zip(trials, sim, strict=True):
        i = r["id"]
        s = r["summary"]
        x = raw[i]
        assert i == g["id"]
        a = describe(r | dict(exam=r["group"]), x, g)
        if supplement:
            a["exam"] = r["cohort"]
            a["p"] = r["arm"]
        a["name"] += " · " + ("近端" if r["binding"] == "near" else "远端")
        a["bind"] = r["binding"]
        a["focus"] = s["first_damage"] or (
            s["confirmed_times"][0][2]
            if s["confirmed_times"]
            else s["interrupts"][0][0]
            if s["interrupts"]
            else s["first_hit"] or 0
        )
        a["note"] = (
            f"指定槽 {r['slot']}　普攻请求 / 起手 / 判定 / 空挥　{s['attack_requests']} / {s['attack_starts']} / {s['casts']} / {s['miss']}　冲刺请求 / 起手　{s['dash_requests']} / {s['dash_starts']}"
        )
        if s["b1"]:
            a["result"] = "开局实例回避反击"
        a["cd"] = [round(f["cd"] * 42) for f in [x["initial"], *x["frames"]]]
        samples.append(a)
    groups = (
        {"new": "新增长冷却", "opened": "首轮已测起点", "legacy": "已公开的 B1"}
        if supplement
        else GROUPS
    )
    options = "".join(
        f'<option value="{k}">{v}</option>'
        for k, v in groups.items()
        if k not in ("all", "near", "far")
    )
    start = source.index('<option value="A">')
    end = source.index("</select>", start)
    source = source[:start] + options + source[end:]
    start = source.index("for(const [id,caption]")
    end = source.index('btn("examples"', start)
    examples = [
        [8, "开局回避反击"],
        [48, "冷却时走位"],
        [138, "远端失误"],
        [98, "提前压制"],
        [83, "旧模型受伤"],
        [125, "规则受伤"],
    ]
    if supplement:
        examples = [[0, "新增冷却组"], [64, "已测起点"], [136, "旧 B1 回归"]]
        for arm, caption in (("extra", "完整特征受伤"), ("champion", "首轮模型受伤")):
            idx = next((r["id"] for r in trials if r["arm"] == arm and r["summary"]["loss"]), None)
            if idx is not None:
                examples.append([idx, caption])
    source = (
        source[:start]
        + "for(const [id,caption] of "
        + json.dumps(examples, ensure_ascii=False)
        + ")"
        + source[end:]
    )
    for x, y in (
        ("SkulAgent 02", "SkulAgent 2.1"),
        ("第二代智能体 · 逐帧对照", "V4.1 · 冷却、转向与远端目标"),
        ("04 &nbsp; +", "04.1 &nbsp; +"),
        (
            '<select aria-label="策略"',
            '<select id="bind" aria-label="指定目标"><option value="">两种绑定</option><option value="near">近端目标</option><option value="far">远端目标</option></select><select aria-label="策略"',
        ),
        ("tapes.filter(x=>", 'tapes.filter(x=>(!$("bind").value||x.bind===$("bind").value)&&'),
        ('$("exam").onchange=', '$("bind").onchange=$("exam").onchange='),
        ('$("exam").value="";$("policy")', '$("bind").value="";$("exam").value="";$("policy")'),
        ("slice(1)):27);", "slice(1)):8);"),
        (
            '"F "+at+" / "+x.end',
            '"真机冲刺冷却 "+x.cd[Math.min(at,x.cd.length-1)]+" 帧　 F "+at+" / "+x.end',
        ),
        ('<a href="episodes.csv">', '<a href="first-gaps.csv">首次分歧</a><a href="episodes.csv">'),
    ):
        source = source.replace(x, y)
    payload = json.dumps(
        samples, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).replace("<", "\\u003c")
    if supplement:
        source = (
            source.replace("V4.1 · 冷却、转向与远端目标", "V4.1 · 冷却特征追加验证")
            .replace("../live/", "../extra-live/")
            .replace("episodes.csv", "supplement.csv")
            .replace("first-gaps.csv", "replay.html")
            .replace("首次分歧", "首轮回放")
            .replace("slice(1)):8);", "slice(1)):0);")
        )
    names = {"champion": "首轮冻结", "extra": "完整特征"} if supplement else LABELS
    source = source.replace("__DATA__", payload).replace(
        "__LABELS__", json.dumps(names, ensure_ascii=False)
    )
    (folder / ("extra.html" if supplement else "replay.html")).write_text(
        source, encoding="utf8", newline="\n"
    )


def overview(folder):
    scores = read(folder / "summary.json")
    g = Figure(861)
    g.text(49, 48, "SKULGYM    /    04.1      +      FROZEN TRANSFER", 16, TEAL, 1)
    g.text(49, 101, "近端和远端目标下的无伤击杀与操作效率", 38, INK, 1)
    g.text(
        49,
        142,
        "普通模式 · 05(Clone) 双树精房　　18 个物理起点 × 2 种绑定 × 2 次重复 × 4 种策略",
        20,
        MUTED,
    )
    g.box(47, 166, 1186, 319)
    for x, title in zip(
        [73, 298, 518, 703, 899, 1086],
        ["真机策略", "无伤击杀", "累计受伤", "击杀帧中位数", "空挥 / 判定", "冲刺起手"],
        strict=True,
    ):
        g.text(x, 209, title, 18, MUTED, 1)
    for j, k in enumerate(LABELS):
        s = scores[f"live/{k}/all"]
        y = 261 + j * 56
        c = TEAL if k == "agent" else BLUE if k == "model" else INK
        g.text(73, y, LABELS[k], 20, c, 1)
        g.text(298, y, f"{s['clean']} / {s['n']}", 22, c, 1)
        g.box(298, y + 7, 147, 5, "#ecdad8", 2)
        g.box(298, y + 7, 147 * s["clean"] / s["n"], 5, c, 2)
        for x, msg in zip(
            [518, 703, 899, 1086],
            [
                f"{s['loss']:g} HP",
                f"{s['median']:g}",
                f"{s['miss']} / {s['casts']}",
                str(s["dash_starts"]),
            ],
            strict=True,
        ):
            g.text(x, y, msg, 21, c, j == 0)
    g.box(47, 507, 1186, 258)
    g.text(74, 546, "真机记录　/　同一起点更换目标后，最初的动作发生变化", 21, INK, 1)
    for j, (name, idx, events) in enumerate(
        [
            ("指定近端", 48, [(12, "首击"), (16, "判定未接触"), (110, "无伤击杀")]),
            ("指定远端", 138, [(16, "同帧交换伤害"), (46, "继续输出"), (146, "带伤击杀")]),
        ]
    ):
        y = 618 + j * 88
        g.text(72, y + 6, f"#{idx:03d}  {name}", 18, INK, 1)
        g.line(271, y, 1145, y, "#bccbd8")
        if j == 1:
            row = read(OUT / "live/session.json")["trials"][idx]["summary"]
            events[1] = (row["hits"][1], "再次命中")
        for z, (frame, msg) in enumerate(events):
            x = 373 + z * 325
            c = AMBER if j and z != 1 else TEAL
            g.dot(x, y, c, 7)
            g.text(x, y - 14, f"F{frame}", 17, c, 1, "middle")
            g.text(x, y + 29, msg, 17, INK, 0, "middle")
    g.text(
        48,
        811,
        "两局均使用冻结的 V4.1 策略。事件间距为示意。样本来自相同房间，重复回合不能视为独立地图。",
        18,
        MUTED,
    )
    g.text(48, 841, "计分保留所有分配。无接触的无伤击杀不计作确认回避。", 16, MUTED)
    g.save(folder / "overview.svg")


def curves(folder):
    g = Figure(845)
    g.text(49, 48, "SKULGYM    /    04.1      +      PPO   |   THREE SEEDS", 16, TEAL, 1)
    g.text(49, 95, "奖励、冷却特征与模仿学习的配对消融", 35, INK, 1)
    g.text(
        49,
        136,
        "相同训练预算，每个点为三个训练种子在 264 个验证任务上的均值。训练种子共享验证初态。",
        18,
        MUTED,
    )
    colors = [TEAL, BLUE, AMBER, "#9748aa", "#6c7780"]
    variants = ["safe", "course", "original", "noextra", "nobc"]
    with (OUT / "training.csv").open(encoding="utf-8-sig") as f:
        lines = [q for q in csv.DictReader(f) if q["val_clean"]]
    for j, name in enumerate(
        ["安全与效率", "前摇专项课程", "原目标奖励", "屏蔽新特征", "无模仿学习"]
    ):
        g.dot(62 + j * 231, 178, colors[j])
        g.text(78 + j * 231, 184, name, 18, colors[j], 1)
    for j, (name, key) in enumerate(
        [
            ("无伤击杀局数", "clean"),
            ("空挥次数", "miss"),
            ("冲刺请求次数", "dash_requests"),
            ("每局耗时（帧）", "elapsed"),
        ]
    ):
        x = 48 + 600 * (j % 2)
        y = 210 + 282 * (j // 2)
        g.box(x, y, 586, 266)
        g.text(x + 23, y + 35, name, 19, INK, 1)
        groups = []
        for v in variants:
            runs = [q for q in lines if q["run"].startswith(v + "-")]
            values = [
                (
                    step,
                    mean(float(q["val_" + key]) for q in runs if int(q["update"]) == step)
                    / (264 if j == 3 else 1),
                )
                for step in (1, 8, 16, 24, 32, 40, 48)
            ]
            groups.append(values)
        high = 264 if not j else int(max(v for group in groups for _, v in group) / 10 + 1) * 10
        low = int(min(v for group in groups for _, v in group) / 10) * 10 if j in (0, 3) else 0
        for n in (low, (high + low) // 2, high):
            b = y + 210 - 151 * (n - low) / (high - low)
            g.text(x + 58, b + 5, str(n), 15, MUTED, 0, "end")
            g.line(x + 70, b, x + 545, b, "#dee6eb")
        for i in (1, 8, 16, 24, 32, 40, 48):
            g.text(x + 70 + i * 475 / 48, y + 239, str(i), 15, MUTED, 0, "middle")
        for group, c in zip(groups, colors, strict=True):
            prev = None
            for step, v in group:
                a = x + 70 + step * 475 / 48
                b = y + 210 - 151 * (v - low) / (high - low)
                if prev:
                    g.line(*prev, a, b, c)
                g.dot(a, b, c, 3.3)
                prev = (a, b)
    g.text(
        49,
        815,
        "横轴为 PPO 更新次数。各曲线只连接实测检查点。验证曲线用于选模，正式盲测另计。",
        18,
        MUTED,
    )
    g.save(folder / "curve.svg")


def generate(folder, trials, raw, sim):
    replay(folder, trials, raw, sim)
    overview(folder)
    curves(folder)
