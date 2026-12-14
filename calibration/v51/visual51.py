"""The same draw conventions for measured and independently simulated tracks."""

from common51 import OUT, ROOT, read, rows, csvread
from tables51 import NAMES, EXAMS
from pathlib import Path
from visual import Figure, TEAL, AMBER, MUTED, BLUE, INK
from statistics import mean
import json


def compact(f, slot):
    mode = f.get("mode", "")
    if isinstance(mode, int):
        mode = {1: "普攻 A", 2: "普攻 B"}.get(mode, "冲刺" if f.get("safe") else "")
    enemies = [
        [
            round(a["x"], 3),
            int(a["hp"]),
            int(a["dir"]),
            int(a["phase"] if a["wind"] else 0),
            int(a.get("hit", 0)),
            int(a.get("missing", False)),
        ]
        for a in f["actors"]
    ]
    return [
        f.get("cmd", 0),
        round(f["x"], 3),
        int(f["hp"]),
        int(f["face"]),
        int(f.get("safe", 0)),
        round(f["cd"] * 42),
        f.get("after", slot),
        int(f.get("loss", 0)),
        int(f.get("kills", 0)),
        mode,
        *enemies,
    ]


def tape(raw, slot):
    if not raw:
        return dict(
            f=[[0, 0, 0, 0, 0, 0, 0, 0, 0, "", [0, 0, 0, 0, 0, 1], [0, 0, 0, 0, 0, 1]]], d=[]
        )
    calls = []
    for d in raw["decisions"]:
        a, b = d["values"] if d["prior"] == 0 else d["values"][::-1]
        calls.append(
            [
                d["t"],
                d["prior"],
                d["selected"],
                round(a, 5),
                round(b, 5),
                *d["choices"],
                int(d["active"]),
                int(all(d["available"])),
            ]
        )
    return dict(f=[compact(f, slot) for f in [raw["initial"], *raw["frames"]]], d=calls)


def events(raw):
    record = []
    focus = 0
    death = 0
    first = 0
    harm = 0
    if not raw:
        return [], 0
    for k, f in enumerate([raw["initial"], *raw["frames"]]):
        event = []
        if k and (k - 1) % 4 == 0:
            d = raw["decisions"][(k - 1) // 4]
            if k == 1:
                event.append("开局选 " + "AB"[d["selected"]])
            if d["active"]:
                if d["changes_key"] and not focus:
                    focus = k
                event.append(
                    "主动切换→"
                    + "AB"[d["selected"]]
                    + (" · 改键" if d["changes_key"] else " · 同键")
                )
        for i, a in enumerate(f["actors"]):
            if k and f["kills"] & (1 << i):
                event.append("AB"[i] + " 死亡")
        if k:
            if min(f["dealt"]) > 0:
                event.append("同时命中")
            elif any(f["dealt"]):
                event.append("命中 " + "AB"[int(f["dealt"][1] > 0)])
            if not first and any(f["dealt"]):
                first = k
            if f["dash"]:
                event.append("冲刺")
            if f["loss"]:
                event.append(f"受伤 −{f['loss']:g}")
                if not harm:
                    harm = k
            if f["before"] != f["after"]:
                event.append("死亡强制切换")
                death = k
        if event:
            record.append([k, " · ".join(event)])
    return record, focus or harm or death or first


def render(folder, packages):
    edits = {}
    for row in csvread(folder / "interventions.csv"):
        if row["opening"] == "True" or row["selected_swap"] != "True":
            continue
        edits.setdefault(int(row["id"]), []).append(
            [
                int(row["tick"]) + 1,
                f"同一模拟状态 · F{int(row['tick']) + 1} 仅改本次选择。保持后剩余 {row['hold_frames']} 帧，承伤 {row['hold_loss']} HP。切换后剩余 {row['swap_frames']} 帧，承伤 {row['swap_loss']} HP。",
            ]
        )
    entries = []
    for stage, (trials, raw, sim) in packages.items():
        for t, s in zip(trials, sim, strict=True):
            i = t["id"]
            r = raw[i]
            q = t["summary"]
            name = t.get("arm", t["policy"])
            tags = [
                tag
                for tag, met in (
                    ("active", "active"),
                    ("wind", "latest_danger"),
                    ("forced", "forced"),
                    ("multi", "multi"),
                    ("hurt", "loss"),
                    ("invalid", "technical"),
                )
                if q[met]
            ]
            ev, focus = events(r)
            result = (
                "未能接管"
                if q["technical"]
                else "无防御对照"
                if name == "idle"
                else "无伤双杀"
                if q["clean"]
                else "带伤双杀"
                if q["kill"]
                else q["status"]
            )
            title = (
                f"{'主' if stage == 'live' else '压' if stage == 'pressure' else '接'} #{i:03}　{NAMES[name]}　{t['name']} · R{t['rep']}"
                + (" · 提前" if t["lead"] else "")
            )
            cards = [
                ["真机结果", result],
                ["主动 / 其中改键", f"{q['active']} / {q['changed']}"],
                ["强制切换 / 同击", f"{q['forced']} / {q['multi']}"],
                ["首杀 / 双杀帧", f"{q['first'] or '—'} / {q['second'] or '—'}"],
                ["累计承伤", f"{q['loss']:g} HP"],
            ]
            note = (
                (
                    f"实体 ID　A {t['ids'][0]}　B {t['ids'][1]}　·　剩余敌人 {q['remaining']}　·　"
                    + ("已确认清房" if q["room_confirmed"] else "未确认清房")
                )
                if not q["technical"]
                else f"未达接管条件，准备阶段损失 {t.get('prefix_loss', 0):g} HP。保留全部分配。"
            )
            statement = f"快速回切 {q['rapid_return']} 次　·　冲刺请求 / 启动 {q['dash_requests']} / {q['dash_starts']}　·　空挥 / 判定 {q['miss']} / {q['casts']}　·　模拟结果 {s['summary']['status']}"
            entries.append(
                dict(
                    i=len(entries),
                    id=i,
                    group=t["cohort"],
                    arm=name,
                    tags=tags,
                    lead=t["lead"],
                    title=title,
                    focus=focus,
                    cards=cards,
                    note=note,
                    summary=statement,
                    file=f"../{stage}/" + t["file"],
                    ev=ev,
                    test=edits.get(i, []) if stage == "live" else [],
                    real=tape(r, t.get("slot", 0)),
                    sim=tape(s, s["slot"]),
                )
            )
    samples = []
    for txt, pred in [
        ("主动换键", lambda x: x["group"] == "blind" and x["id"] == 12),
        ("快速回切", lambda x: x["id"] == 92 and x["group"] == "blind"),
        ("保持更快", lambda x: x["id"] == 176 and x["group"] == "blind"),
        ("仅开局失分", lambda x: x["id"] == 172 and x["group"] == "blind"),
        ("死亡接战", lambda x: x["id"] == 42 and x["group"] == "blind"),
        (
            "长冷却失分",
            lambda x: x["group"] == "pressure" and x["arm"] == "active" and "hurt" in x["tags"],
        ),
        ("前摇中接战", lambda x: x["group"] == "handover" and x["arm"]!="idle" and "wind" in x["tags"]),
        ("准备异常", lambda x: "invalid" in x["tags"]),
    ]:
        x = next((e for e in entries if pred(e)), None)
        if x:
            samples.append([x["i"], txt])
    template = Path(__file__).with_name("replay51.html").read_text(encoding="utf8")
    packed = json.dumps(
        entries, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).replace("<", "\\u003c")
    template = (
        template.replace("__TAPES__", packed)
        .replace("__ARMS__", json.dumps(NAMES, ensure_ascii=False))
        .replace("__CASES__", json.dumps(samples, ensure_ascii=False))
    )
    (folder / "replay.html").write_text(template, encoding="utf8", newline="\n")
    print("replay", len(entries), samples)


def learning(folder):
    g = Figure(822)
    g.text(48, 46, "SKULGYM    /    05.1     +     SELECTOR PPO", 16, TEAL, 1)
    g.text(48, 94, "高层选敌网络的验证表现", 36, INK, 1)
    g.text(
        48,
        135,
        "三种子均值。每个检查点从同一批 193 个有效模拟起点闭环到终局，低层参数完全冻结。",
        18,
        MUTED,
    )
    for j, (k, v) in enumerate(((TEAL, "自由切换"), (BLUE, "迟滞与切换成本"))):
        g.dot(58 + 260 * j, 172, k)
        g.text(76 + 260 * j, 179, v, 17, k, 1)
    g.text(684, 179, "横轴为 PPO 更新次数，0 为模仿学习后", 16, MUTED)
    bank = csvread(folder / "training.csv")
    for j, (metric, name) in enumerate(
        [
            ("clean", "全程无伤双杀局数"),
            ("p95", "双杀帧 P95"),
            ("active", "主动切换次数"),
            ("unchanged", "其中低层按键未变"),
        ]
    ):
        x = 48 + j % 2 * 600
        y = 205 + j // 2 * 280
        g.box(x, y, 586, 265)
        g.text(x + 26, y + 39, name, 20, INK, 1)
        series = []
        for mode in ("free", "hysteresis"):
            q = [
                t
                for t in bank
                if t["stage"] == "train" and t["run"].startswith(mode) and t["val_" + metric]
            ]
            series.append(
                [
                    (step, mean(float(t["val_" + metric]) for t in q if int(t["step"]) == step))
                    for step in range(0, 37, 6)
                ]
            )
        vals = [v for p in series for _, v in p]
        lo = max(0, min(vals) // 5 * 5 - 2)
        hi = int(max(vals) // 5 + 1) * 5

        def pos(t, base=y, b=lo, h=hi):
            return base + 207 - 147 * (t - b) / (h - b)

        for v in (lo, (lo + hi) // 2, hi):
            g.text(x + 56, pos(v) + 5, f"{v:g}", 14, MUTED, 0, "end")
            g.line(x + 67, pos(v), x + 544, pos(v), "#d7e1ea")
        for i in range(0, 37, 6):
            g.text(x + 69 + 13 * i, y + 238, str(i), 15, MUTED, 0, "middle")
        for points, c in zip(series, (TEAL, BLUE), strict=True):
            prev = None
            for i, v in points:
                curr = (x + 69 + i * 13, pos(v))
                if prev:
                    g.line(*prev, *curr, c)
                g.dot(*curr, c, 4)
                prev = curr
    g.text(
        48,
        798,
        "入选模型为种子 11371 的自由切换第 18 次更新，最高优先级是双杀、安全和尾部风险。",
        17,
        MUTED,
    )
    g.save(folder / "learning.svg")


def overview(folder):
    stats = read(folder / "summary.json")
    g = Figure(935)
    g.text(48, 48, "SKULGYM    /    05.1     +     TARGET SELECTION", 16, TEAL, 1)
    g.text(48, 99, "改变优先目标，能否改变战斗结果？", 36, INK, 1)
    g.text(
        48,
        140,
        "主盲测 · 20 个物理起点 × 3 次重复。每局由策略自行选择，不在近端与远端结果中择优。",
        19,
        MUTED,
    )
    g.box(47, 165, 1186, 470)
    cols = [72, 307, 476, 644, 840, 1015]
    for x, t in zip(
        cols,
        [
            "真机策略",
            "无伤 / 分配",
            "无伤 / 有效",
            "中位 / P95 帧",
            "空挥 / 判定",
            "主动 / 其中改键",
        ],
        strict=True,
    ):
        g.text(x, 206, t, 17, MUTED, 1)
    for j, name in enumerate(
        ("active", "opening", "near", "far", "nearest_live", "low_hp", "warning", "guard")
    ):
        s = stats["live/blind/" + name]
        y = 250 + 48 * j
        c = TEAL if not j else BLUE if j == 1 else INK
        if j < 2:
            g.box(58, y - 29, 1164, 40, "#e7f6f3" if j == 0 else "#edf3fc", 6)
        for x, t in zip(
            cols,
            [
                NAMES[name],
                f"{s['clean']}/{s['n']}",
                f"{s['clean_valid']}/{s['valid']}",
                f"{s['median']:g} / {s['p95']:g}",
                f"{s['miss']}/{s['casts']}",
                f"{s['active']} / {s['changed']}",
            ],
            strict=True,
        ):
            g.text(x, y, t, 19, c, j < 2)
    g.box(47, 658, 1186, 186)
    g.text(74, 699, "同一模拟快照下，只改变一次高层选择", 22, INK, 1)
    q = [
        t
        for t in csvread(folder / "interventions.csv")
        if t["opening"] == "False" and t["selected_swap"] == "True"
    ]
    x = 73
    for k, color, name in (
        ("swap", TEAL, "切换更好"),
        ("tie", "#acc0d3", "相同"),
        ("hold", AMBER, "保持更好"),
    ):
        n = sum(t["preference"] == k for t in q)
        width = 1126 * n / len(q)
        g.box(x, 724, width, 27, color, 0)
        g.text(x + width / 2, 789, f"{n} 次", 19, INK, 1, "middle")
        g.text(x + width / 2, 816, name, 15, MUTED, 0, "middle")
        x += width
    g.text(
        48,
        882,
        "分支优先比较双杀与无伤，再比较承伤、耗时和空挥。多个切换可能发生在同一局，不能累加为整局收益。",
        17,
        MUTED,
    )
    g.text(
        48, 913, "正式测试保留准备失败，时间仅对成功双杀计。主动防御规则为独立整套系统。", 16, AMBER
    )
    g.save(folder / "overview.svg")
