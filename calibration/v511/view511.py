"""V5.1.1 transparent post-hoc decision traces and locally rendered figures."""

import json
from pathlib import Path
from common511 import OUT, ROOT, CFG, read, rows, csvread, write, sha
from tables511 import NAMES, TITLES
from visual51 import tape, events
from visual import Figure, TEAL, BLUE, AMBER, MUTED, INK


def series(raw, slot):
    graphics = tape(raw, slot)
    for v, c in zip(graphics["d"], raw.get("decisions", []), strict=True):
        v.extend([c["code"], int(c["veto"]), int(c.get("override", False))])
    return graphics


def opening_text(initial):
    out = []
    for k, f in enumerate(initial["actors"]):
        out.append(
            f"{'AB'[k]} 距离 {f['x'] - initial['x']:+.2f}　朝{'左' if f['dir'] < 0 else '右'}　"
            + (f"前摇 {f['phase']}/45" if f["wind"] else "无前摇")
        )
    return "接管时 冲刺冷却 " + str(round(initial["cd"] * 42)) + " 帧　" + "　·　".join(out)


def replay(folder, packs):
    edits = {}
    for r in csvread(folder / "effects.csv"):
        if r["phase"] not in ("timing", "exam"):
            continue
        edits.setdefault((r["phase"], int(r["id"])), []).append(
            [
                int(r["tick"]) + 1,
                f"模拟干预 · 当次按键{'相同' if r['changed'] == 'False' else '不同'}。保持后剩余 {r['keep_frames']} 帧、损失 {r['keep_loss']} HP，换序后剩余 {r['swap_frames']} 帧、损失 {r['swap_loss']} HP。",
            ]
        )
    records = []
    for phase, (trials, raw, sim) in packs.items():
        for t, p in zip(trials, sim, strict=True):
            r = raw[t["id"]]
            i = t["id"]
            s = t["summary"]
            tags = [
                z
                for z, k in (
                    ("active", "active"),
                    ("hurt", "loss"),
                    ("invalid", "technical"),
                    ("multi", "multi"),
                    ("forced", "forced"),
                    ("wind", "survivor_wind"),
                )
                if s[k]
            ]
            ev, focus = events(r)
            q = r.get("frames", [])
            before = []
            veto = edit = 0
            for d in r.get("decisions", []):
                tick = d["t"] + 1
                if tick > len(q):
                    continue
                if d["veto"]:
                    ev.append([tick, "同键保持"])
                    veto += 1
                if d.get("override"):
                    ev.append([tick, "走位纠错"])
                    edit += 1
                    tags.append("override")
                if d["code"] in (6, 7, 8) and not any(z["dash"] for z in q[tick - 1 : tick + 3]):
                    ev.append([tick, "冲刺请求未启动"])
                    tags.append("denied")
            if edit:
                focus = next(k for k, msg in ev if msg == "走位纠错")
            elif veto:
                focus = next(k for k, msg in ev if msg == "同键保持")
            if s["loss"]:
                focus = next(k for k, f in enumerate(q, 1) if f["loss"])
            if t["lead"]:
                ev.append([t["lead"], "原接管时刻"])
            if s["technical"]:
                ev.append([len(q), "记录中断"])
                focus = len(q)
            ev.sort()
            group = t["cohort"]
            role = f"提前 {t['lead']} 帧" if t["lead"] else "原时刻"
            title = (
                f"{'时机' if phase == 'timing' else '验收'} #{i:03}　{t['name']} · {NAMES[t['arm']]} · R{t['rep']}"
                + (" · " + role if phase == "timing" else "")
            )
            cards = [
                [
                    "实测结果",
                    "技术失败"
                    if s["technical"]
                    else "无伤双杀"
                    if s["clean"]
                    else "带伤双杀"
                    if s["kill"]
                    else s["status"],
                ],
                ["累计 / 提前承伤", f"{s['loss']:g} / {s['early_loss']:g} HP"],
                ["切换 / 未改键", f"{s['active']} / {s['unchanged']}"],
                ["同键保持 / 纠错", f"{veto} / {edit}"],
                ["首杀 / 双杀帧", f"{s['first'] or '—'} / {s['second'] or '—'}"],
            ]
            desc = f"首杀后损失 {s['post_loss']:g} HP　·　冲刺请求 / 启动 {s['dash_requests']} / {s['dash_starts']}　·　空挥 / 判定 {s['miss']} / {s['casts']}　·　模拟损失 {p['summary']['loss']:g} HP"
            note = (
                f"A / B 物理 ID　{t['ids'][0]} / {t['ids'][1]}　·　剩余敌人 {s['remaining']}　·　未确认清房"
                if t.get("ids")
                else "无绑定"
            )
            if s["technical"]:
                note += "　·　只显示已收到确认的帧"
            records.append(
                dict(
                    i=len(records),
                    stage=phase,
                    id=i,
                    arm=t["arm"],
                    rep=t["rep"],
                    name=t["name"],
                    lead=t["lead"],
                    group=group,
                    title=title,
                    cards=cards,
                    focus=focus,
                    tags=tags,
                    real=series(r, t.get("slot", 0)),
                    sim=series(p, p["slot"]),
                    summary=desc,
                    note=note,
                    open=opening_text(r["initial"]) if r else "无接管证据",
                    before=before,
                    ev=ev,
                    file=f"../{phase}/" + t["file"],
                    test=edits.get((phase, i), []),
                )
            )
    for r in records:
        siblings = []
        for other in records:
            if (
                other is r
                or r["stage"] != other["stage"]
                or other["name"] != r["name"]
                or r["rep"] != other["rep"]
            ):
                continue
            if r["stage"] == "timing" and r["lead"] != other["lead"] and r["arm"] != other["arm"]:
                continue
            siblings.append(
                [
                    other["i"],
                    NAMES[other["arm"]]
                    + (f" −{other['lead']} 帧" if r["stage"] == "timing" else ""),
                ]
            )
        r["siblings"] = siblings
    samples = []
    for caption, predicate in [
        ("接管过晚", lambda r: r["stage"] == "timing" and r["id"] == 18),
        (
            "提前避让",
            lambda r: (
                r["stage"] == "timing"
                and r["arm"] == "active"
                and r["lead"] == 8
                and r["name"] == "pressure-0-tight"
                and r["rep"] == 1
            ),
        ),
        ("同键保持", lambda r: r["arm"] == "key_gate" and any(z == "同键保持" for _, z in r["ev"])),
        ("走位纠错", lambda r: r["arm"] == "defence" and "override" in r["tags"]),
        ("冷却拒绝", lambda r: "denied" in r["tags"]),
        ("前摇接战", lambda r: r["group"] == "handover" and "wind" in r["tags"]),
        ("不中断战斗", lambda r: r["group"] == "continuous" and r["arm"] == "near"),
        ("技术失败", lambda r: "invalid" in r["tags"]),
    ]:
        item = next((r for r in records if predicate(r)), None)
        if item:
            samples.append((item["i"], caption))
    template = Path(__file__).with_name("replay511.html").read_text(encoding="utf8")
    payload = json.dumps(
        records, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")
    html = (
        template.replace("__TAPES__", payload)
        .replace("__CASES__", json.dumps(samples, ensure_ascii=False))
        .replace("__ARMS__", json.dumps(NAMES, ensure_ascii=False))
    )
    (folder / "replay.html").write_text(html, encoding="utf8", newline="\n")
    print("replays", len(records), samples, flush=True)


def plot_timing(folder, catalog):
    g = Figure(898)
    g.text(47, 48, "SKULGYM    /    V5.1.1        +       TIMING STUDY", 16, TEAL, 1)
    g.text(47, 102, "同一冻结策略，提前接管能减少多少伤害？", 36, INK, 1)
    g.text(
        47, 145, "8 个已公开的压力起点 × 3 次重复 · 整段计分，所有组在同一世界时刻截止", 19, MUTED
    )
    g.box(46, 173, 1188, 319)
    for col, title in zip(
        (76, 284, 774, 927, 1084),
        ("接管方式", "真机无伤双杀", "真机承伤", "模拟无伤", "模拟承伤"),
        strict=True,
    ):
        g.text(col, 215, title, 18, MUTED, 1)
    for j, k in enumerate((0, 4, 8, 16)):
        a, b = [catalog[f"{kind}/timing/active/{k}"] for kind in ("live", "sim")]
        y = 267 + j * 60
        g.text(76, y, "原时刻" if not k else f"提前 {k} 帧", 20, INK, 1)
        g.box(284, y - 18, 333, 18, "#e3ebef", 5)
        g.box(284, y - 18, a["clean"] * 333 / a["n"], 18, BLUE if j == 0 else TEAL, 5)
        g.text(644, y, f"{a['clean']}/{a['n']}", 20, INK, 1)
        g.text(774, y, f"{a['loss']:g} HP", 19, INK)
        g.text(927, y, f"{b['clean']}/{b['n']}", 19, INK)
        g.text(1084, y, f"{b['loss']:g} HP", 19, INK)
    g.box(46, 520, 1188, 250)
    g.text(73, 562, "原接管后前 16 帧内受伤的训练样本", 22, INK, 1)
    q = read(folder / "class-stats.json")
    x = 73
    for key, title, c in [
        ("priority", "选敌可纠正", BLUE),
        ("controls", "需底层改键", TEAL),
        ("late", "当前动作空间内无解", AMBER),
    ]:
        width = 1123 * q[key] / q["fail"]
        g.box(x, 587, width, 32, c, 0)
        x += width
    for j, (key, title, c) in enumerate(
        [
            ("priority", "换序有安全路径", BLUE),
            ("controls", "只有底层改键能避伤", TEAL),
            ("late", "前四步无安全输入", AMBER),
        ]
    ):
        x = 77 + j * 377
        g.text(x, 672, f"{q[key]} / {q['fail']}", 27, c, 1)
        g.text(x, 712, title, 19, INK)
    g.text(
        75,
        749,
        "分支穷举只反映该批模拟器、快照、九种地面动作及四帧频率。不能据此推定相同真机起点无解。",
        16,
        MUTED,
    )
    g.text(
        48,
        822,
        "提前接管是诊断性干预。模型在线只使用当前与历史观测，不接收准备程序或未来伤害时刻。",
        18,
        MUTED,
    )
    g.text(48, 861, "独立压力、连续作战、接战专项均保留原始接管点，另表报告。", 17, TEAL, 1)
    g.save(folder / "overview.svg")


def plot_validation(folder):
    g = Figure(693)
    g.text(48, 47, "SKULGYM   /   V5.1.1      +      ONE OPTIMIZATION ROUND", 16, TEAL, 1)
    g.text(48, 100, "只改高层或只改走位，分支独立验证", 36, INK, 1)
    g.text(48, 142, "同一组 232 个验证任务。每个分支限定四次保存，横轴为训练更新次数。", 18, MUTED)
    ref = read(OUT / "model/selection.json")
    for k, (kind, title, col) in enumerate(
        (("target_ft", "仅高层微调", BLUE), ("defence", "仅走位纠错", TEAL))
    ):
        data = [r for r in csvread(folder / "validation.csv") if r["arm"] == kind]
        selected = next(x["update"] for x in ref["trained"] if x["mode"] == kind)
        left = 46 + 600 * k
        g.box(left, 175, 587, 397)
        g.text(left + 24, 221, title, 21, INK, 1)
        g.text(left + 556, 221, f"保留第 {selected} 轮", 17, col, 1, "end")
        for v in (174, 178, 182, 186):
            y = 473 - (v - 174) * 16
            g.line(left + 66, y, left + 538, y, "#d6e2ed")
            g.text(left + 52, y + 5, str(v), 15, MUTED, 0, "end")
        prev = None
        values = [(0, ref["baseline"]["active"]["clean"])] + [
            (int(r["update"]), int(r["clean"])) for r in data
        ]
        for step, value in values:
            x = left + 70 + step * 465 / values[-1][0]
            y = 473 - (value - 174) * 16
            if prev:
                g.line(*prev, x, y, col)
            g.dot(x, y, col, 7 if step == selected else 4)
            g.text(x, y - 18, str(value), 17, INK, step == selected, "middle")
            g.text(x, 507, str(step), 15, MUTED, 0, "middle")
            prev = x, y
        g.text(left + 25, 549, "纵轴为全程无伤双杀局数", 16, MUTED)
    g.text(
        47,
        619,
        "两个分支均保留原底层网络。走位纠错只在观察到危险且冲刺不可用时，允许独立小网络替换移动指令。",
        17,
        MUTED,
    )
    g.text(47, 660, "不使用真机成绩回选。未对照高层和走位同时改变的组合。", 17, AMBER)
    g.save(folder / "learning.svg")
