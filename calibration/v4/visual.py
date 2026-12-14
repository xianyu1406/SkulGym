"""Offline geometric replays of the measured tapes and independent simulations."""

import itertools
import json
from pathlib import Path

from audit import csvsave
from design import OUT
from diagnose import simulations
from judge import read
from tables import NAMES


def compact(frame):
    pid = frame.get("player")
    entities = frame["actors"]
    ids = [pid] + [e["id"] for e in entities]
    rectangles = []
    for ev in frame.get("events", []):
        if ev["kind"] == "cast" and ev["hasBox"] and ev["src"] in ids:
            rectangles.append(
                [ids.index(ev["src"]), round(ev["box"][0], 3), round(ev["box"][2], 3)]
            )
    actors = [
        [
            round(frame["x"], 3),
            int(frame["hp"]),
            int(frame.get("face", 0)),
            0,
            int(frame.get("loss", 0)),
            0,
        ]
    ]
    for a in entities:
        actors.append(
            [
                round(a["x"], 3),
                int(a["hp"]),
                int(a["dir"]),
                int(a["phase"] if a["wind"] else 0),
                int(a.get("hit", 0)),
                int(a.get("cancel", 0)),
            ]
        )
    mode = frame.get("mode", "")
    if isinstance(mode, int):
        mode = {1: "AttackA", 2: "AttackB"}.get(mode, "Dash" if frame.get("safe") else "")
    contacts = frame.get("contacts", [])
    contact = "" if not contacts else "回避" if any(c[3] for c in contacts) else "结算"
    return [
        int(frame.get("cmd", 0)),
        int(frame.get("safe", 0)),
        mode,
        int(frame.get("loss", 0)),
        int(frame.get("deal", 0)),
        int(frame.get("kill", 0)),
        contact,
        len(frame.get("enemy_casts", [])),
        actors,
        rectangles,
    ]


def tag(s):
    if s["loss"]:
        return "受伤后击杀" if s["kill"] else "受伤"
    if s["full"]:
        return "指定目标完整链"
    if s["chain_any"]:
        return "回避第二威胁"
    if s["clean_counter"]:
        return "回避后反击"
    if s["no_cast_clean"]:
        return "无判定无伤"
    if s["clean"]:
        return "无伤击杀"
    return s["status"]


def describe(t, r, sim):
    s = t["summary"]
    frames = [r["initial"], *r["frames"]]
    events = []
    for j, f in enumerate(frames):
        note = []
        for k, a in enumerate(f["actors"]):
            label = "目标" if not k else "第二威胁"
            if a["wind"] and (j == 0 or not frames[j - 1]["actors"][k]["wind"]):
                note.append(label + "前摇")
            if a["cancel"]:
                note.append(label + "被打断")
        if j and f["deal"]:
            note.append(
                ("反击" if j in [v[-1] for v in s["links"]] else "命中")
                + " −"
                + str(int(f["deal"]))
            )
        if j and f["dash"]:
            note.append("冲刺")
        for src, serial in f["enemy_casts"] if j else []:
            if not any(c[0] == src and c[1] == serial for c in f["contacts"]):
                note.append("判定未接触")
        if j and f["loss"]:
            note.append("受伤 −" + str(int(f["loss"])))
        for v in s["confirmed_times"]:
            if j == v[2]:
                note.append("确认回避" + ("目标" if v[3] == t["target"] else "第二威胁"))
        if j and f["kill"]:
            note.append("指定目标死亡")
        if note:
            events.append([j, " · ".join(note)])
    focus = s["first_damage"] or (
        s["confirmed_times"][0][2]
        if s["confirmed_times"]
        else s["interrupts"][0][0]
        if s["interrupts"]
        else s["first_hit"] or 0
    )
    note = {
        27: "第 78 帧为指定目标的实际接触，第 110 帧再次命中。",
        28: "三次打断阻止了判定，不能计入回避。",
        68: "第 126 帧回避的是第二威胁，严格链未通过。",
        39: "禁用冲刺后，第 3 帧失去 6 HP。",
        18: "第 26 帧开始，第二段普攻横移出现分歧。下方为冻结时的模拟器。",
    }
    return dict(
        i=t["id"],
        name=t["name"],
        p=t["policy"],
        exam=t["exam"],
        r=t["rep"],
        ids=[t["target"], t["second"]],
        result=tag(s),
        sim=tag(sim["summary"]),
        count=f"{s['opportunities']} / {s['contacts']} / {s['confirmed']}",
        hits=f"{s['first_hit'] or '—'} / {s['kill_frame'] or '—'}",
        loss=int(s["loss"]),
        ev=events,
        file=t["file"],
        focus=29 if t["id"] == 18 else focus,
        note=note.get(t["id"], ""),
        a=[compact(f) for f in frames],
        b=[compact(f) for f in [sim["initial"], *sim["frames"]]],
    )


INK = "#152c42"
MUTED = "#516a7c"
TEAL = "#067f70"
BLUE = "#2c62b7"
AMBER = "#ac510d"
VIOLET = "#954da9"


class Figure:
    def __init__(self, h):
        self.lines = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="1280" height="{h}" viewBox="0 0 1280 {h}">',
            '<rect width="100%" height="100%" fill="#f1f5f8"/>',
        ]

    def text(self, x, y, txt, size=20, color=INK, bold=0, align="start"):
        w = 700 if bold else 400
        self.lines.append(
            f'<text x="{x}" y="{y}" font-family="Microsoft YaHei, sans-serif" font-weight="{w}" text-anchor="{align}" font-size="{size}" fill="{color}">{txt}</text>'
        )

    def box(self, x, y, w, h, c="#fff", r=12):
        self.lines.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{c}"/>')

    def line(self, x, y, z, h, c):
        self.lines.append(
            f'<line x1="{x}" x2="{z}" y1="{y}" y2="{h}" stroke="{c}" stroke-width="1.5"/>'
        )

    def dot(self, x, y, c, r=6):
        self.lines.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{c}"/>')

    def save(self, file):
        file.write_text("\n".join([*self.lines, "</svg>"]), encoding="utf8", newline="\n")


def overview(out, tapes):
    stats = read(out / "summary.json")
    g = Figure(855)
    g.text(50, 47, "SKULGYM    /    04      +      REAL-WORLD TRANSFER", 16, TEAL, 1)
    g.text(50, 97, "第二代智能体在真实反击下完成回避和反击，与防御规则并列", 35, INK, 1)
    g.text(
        50,
        137,
        "普通模式 · 第一章双树精房　   14 个起点 × 6 种策略 × 3 次交错测试　   252 局全部纳入　   每 4 帧决策",
        19,
        MUTED,
    )
    g.box(48, 164, 1184, 393)
    g.text(77, 204, "真机策略", 20, INK, 1)
    cols = [
        ("A", "clean", "A  自由无伤击杀"),
        ("ready", "clean_counter", "B1  已有前摇回击无伤"),
        ("fresh", "full", "B2  指定目标完整链"),
    ]
    for col, (_, _, title) in enumerate(cols):
        g.text(305 + col * 306, 204, title, 19, INK, 1)
    for j, (policy, label) in enumerate(NAMES.items()):
        y = 252 + j * 49
        c = TEAL if j == 0 else BLUE if j == 1 else MUTED
        g.text(77, y, label, 19, c, j < 2)
        for col, (exam, metric, _) in enumerate(cols):
            x = 305 + col * 306
            a = stats["live/" + exam + "/" + policy]
            g.box(x, y - 15, 165, 15, "#e5edf2", 4)
            n = a["n"]
            v = a[metric]
            if v:
                g.box(x, y - 15, round(v / n * 165, 2), 15, c, 4)
            g.text(x + 185, y, f"{v} / {n}", 19, c, 1)
    g.text(
        77,
        536,
        "B2 中，第二代有 5 局回避的是另一只树精，1 局打断敌方前摇。防御规则 12 局均未遇到实际判定。",
        17,
        AMBER,
    )
    g.box(48, 579, 1184, 205)
    g.text(77, 620, "#027    /    B-first1    ·    指定目标完成反击，玩家无伤击杀", 22, INK, 1)
    g.text(1202, 620, "60 帧 / 秒", 17, MUTED, 0, "end")
    g.line(135, 698, 1129, 698, "#91b3be")
    example = tapes[27]["summary"]
    link = example["links"][0]
    for k, (t, txt) in enumerate(
        zip(
            [example["first_hit"], *link[:3], link[-1], example["kill_frame"]],
            ["首击", "目标前摇", "冲刺", "接触回避", "再次命中", "击杀"],
            strict=True,
        )
    ):
        x = 135 + k * 198
        color = BLUE if k == 1 else TEAL
        g.dot(x, 698, color, 9)
        g.text(x, 678, "F" + str(t), 20, color, 1, "middle")
        g.text(x, 740, txt, 20, INK, 0, "middle")
    g.text(
        50,
        824,
        "时间线按事件等距排列。B1 接管时已出现前摇。B2 要求首击后出现来自指定目标的新前摇，且实际接触时回避生效。",
        17,
        MUTED,
    )
    g.save(out / "overview.svg")


def curves(out):
    rows = []
    g = Figure(855)
    g.text(48, 45, "SKULAGENT    /    02      +      PPO   ·   RTX 5070 Ti Laptop", 16, TEAL, 1)
    g.text(48, 95, "训练与选模记录", 36, INK, 1)
    g.text(
        48,
        134,
        "固定验证组共 14 个起点。折线只连接实际评估的检查点。大圆点标出各次训练保留的更新轮次。",
        19,
        MUTED,
    )
    g.dot(61, 170, TEAL)
    g.text(78, 175, "无伤击杀局占比", 17, TEAL)
    g.dot(295, 170, BLUE)
    g.text(312, 175, "已有前摇组回击局占比", 17, BLUE)
    g.dot(613, 170, AMBER)
    g.text(630, 175, "训练回合无伤率（滚动 5 轮）", 17, AMBER)
    g.dot(947, 170, VIOLET)
    g.text(964, 175, "B2 训练期链条指标", 17, VIOLET)
    for j, (folder, name) in enumerate(
        [
            ("ppo2", "2 帧基础策略"),
            ("ppo4", "4 帧基础策略"),
            ("response4", "4 帧回击奖励"),
            ("target4", "4 帧指定目标奖励"),
        ]
    ):
        data = [
            json.loads(x)
            for x in (OUT / folder / "train.jsonl").read_text(encoding="utf8").splitlines()
        ]
        head = read(OUT / folder / "summary.json")
        x = 48 + (j % 2) * 600
        y = 198 + (j // 2) * 295
        g.box(x, y, 585, 278)
        g.text(x + 22, y + 37, name, 21, INK, 1)
        g.text(x + 561, y + 37, f"保留 {head['chosen']} / {len(data)} 轮", 16, MUTED, 0, "end")
        for k in (0, 50, 100):
            b = y + 220 - 1.45 * k
            g.text(x + 66, b + 5, f"{k}%", 14, MUTED, 0, "end")
            g.line(x + 78, b, x + 553, b, "#d9e2e9")
        for k in (0, len(data) // 2, len(data)):
            g.text(x + 78 + k * 475 / len(data), y + 249, str(k), 15, MUTED, 0, "middle")
        pts = [[], [], [], []]
        for i, row in enumerate(data):
            window = data[max(0, i - 4) : i + 1]
            q = sum(a["episodes"] for a in window)
            moving = sum(a["clean"] for a in window) / q if q else None
            val = row.get("validation")
            pct = sum(r["clean"] for r in val.values()) / 14 if val else None
            counter = val["ready"]["counter"] / 4 if val else None
            chain = val["fresh"]["chain"] / 4 if val else None
            rows.append(
                dict(
                    run=folder,
                    selected=row["update"] == head["chosen"],
                    **{k: v for k, v in row.items() if k not in ("validation", "score")},
                    validation_clean=pct,
                    validation_ready_counter=counter,
                    training_clean_5=moving,
                    dev_chain=chain,
                    score=row.get("score"),
                )
            )
            for arr, measure in zip(pts, (pct, counter, moving, chain), strict=True):
                if measure is not None:
                    arr.append(
                        (
                            x + 78 + row["update"] * 475 / len(data),
                            y + 220 - 145 * measure,
                            row["update"],
                        )
                    )
        for index in (2, 1, 0, 3):
            c = (TEAL, BLUE, AMBER, VIOLET)[index]
            points = pts[index]
            for a, b in itertools.pairwise(points):
                if index == 2 and b[2] - a[2] > 1:
                    continue
                g.line(*a[:2], *b[:2], c)
            for a, b, step in points:
                g.dot(
                    a,
                    b,
                    c,
                    6 if step == head["chosen"] and index == 0 else 2.5 if index != 2 else 1.1,
                )
    csvsave(out / "training.csv", rows)
    g.text(
        50,
        827,
        "横轴为更新轮次。紫线是训练用近似指标，仅右下图限制指定反击来源。严格链另按动作实例复算。最终采用右下图第 42 轮。",
        17,
        MUTED,
    )
    g.save(out / "curve.svg")


def generate(out, trials, raw):
    tape = [describe(t, raw[t["id"]], m) for t, m in zip(trials, simulations(out), strict=True)]
    body = Path(__file__).with_name("replay.html").read_text(encoding="utf8")
    packed = json.dumps(tape, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace(
        "<", "\\u003c"
    )
    html = body.replace("__DATA__", packed).replace(
        "__LABELS__", json.dumps(NAMES, ensure_ascii=False)
    )
    (out / "replay.html").write_text(html, encoding="utf8", newline="\n")
    overview(out, trials)
    curves(out)
