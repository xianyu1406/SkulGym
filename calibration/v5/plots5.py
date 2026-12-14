"""Offline dual-track telemetry visualization; no game assets."""

from pathlib import Path
import json
from shared5 import ROOT, OUT, read, csvread
from tables5 import NAMES
from visual import Figure, INK, TEAL, BLUE, AMBER, MUTED

ROUTES = {
    "switch": "切换接战",
    "other_first": "非优先先死",
    "same_tick": "同帧双杀",
    "no_kill": "未完成",
}
ROLES = {"near": "近端", "far": "远端", "slot0": "固定 A", "slot1": "固定 B"}
STAGES = {"first": "首轮", "final": "盲测", "cold": "回归"}


def simplify(frame, priority):
    f = frame
    mode = f.get("mode", "")
    if isinstance(mode, int):
        mode = {1: "普攻 A", 2: "普攻 B"}.get(mode, "冲刺" if f.get("safe") else "")
    enemies = [
        [
            round(a["x"], 3),
            int(a["hp"]),
            int(a["dir"]),
            int(a["phase"]) if a["wind"] else 0,
            int(a.get("hit", 0)),
            int(a.get("cancel", 0)),
            int(a.get("missing", False)),
        ]
        for a in f["actors"]
    ]
    w = f.get("world", {})
    return [
        f.get("cmd", 0),
        int(f["hp"]),
        round(f["x"], 3),
        int(f["face"]),
        mode,
        int(f.get("safe", 0)),
        round(f["cd"] * 42),
        f.get("after", priority),
        *enemies,
        int(f.get("loss", 0)),
        int(f.get("kills", 0)),
        len(f.get("enemy_casts", [])),
        [w.get(k) for k in ("enemy_count", "wave_empty", "exit_available", "room_confirmed")],
    ]


def collect(stage, trials, raw, sim):
    answer = []
    for t, p in zip(trials, sim, strict=True):
        if t["id"] not in raw or not raw[t["id"]]:
            continue
        s = t["summary"]
        r = raw[t["id"]]
        ev = []
        live = [r["initial"], *r["frames"]]
        for j, row in enumerate(live):
            msgs = []
            if t["lead"] and j == t["lead"]:
                msgs.append("原接管时刻")
            for k, a in enumerate(row["actors"]):
                mark = "AB"[k]
                if a["wind"] and (j == 0 or not live[j - 1]["actors"][k]["wind"]):
                    msgs.append(mark + " 前摇")
                if j and row["dealt"][k] > 0:
                    msgs.append(mark + " −" + str(int(row["dealt"][k])))
                if j and row["kills"] & (1 << k):
                    msgs.append(mark + " 死亡")
            if j:
                if row["before"] != row["after"]:
                    msgs.append("切换至 " + "AB"[row["after"]])
                if s["switched"] and s["next_hit"] == j:
                    msgs.append("接战命中")
                if row["loss"]:
                    msgs.append("受伤 −" + str(int(row["loss"])))
                if row["dash"]:
                    msgs.append("冲刺")
                if any(c[3] for c in row["contacts"]):
                    msgs.append("接触回避")
                if row["cast"] and not row["any_hit"]:
                    msgs.append("空挥")
            if msgs:
                ev.append([j, " · ".join(msgs)])
        route = "准备失败" if s["technical"] else ROUTES[s["route"]]
        focus = s["first"] if s["first"] else 0
        if s["loss"]:
            focus = next(j for j, f in enumerate(live) if j > 0 and f["loss"])
        title = f"{STAGES[stage]} #{t['id']:03}　{t['name']} · {NAMES[t['policy']]} · {ROLES[t['binding']]} · R{t['rep']}"
        if t["lead"]:
            title += " · 提前 16"
        note = f"出生实体 A {t['ids'][0]}　B {t['ids'][1]}　优先槽 真机 {'AB'[t['slot']]} / 模拟 {'AB'[p['slot']]}　"
        note += f"首杀后新增承伤 {s['post_loss']:g} HP　"
        if s["switched"]:
            note += f"切换时余 {s['switch_remain']} HP，{s['finish_delay']} 帧后完成双杀。"
        if s["technical"]:
            note += "准备条件未满足，保留分配并计失败。"
        cards = [
            ["真机路径", route],
            ["首杀 / 双杀帧", f"{s['first'] or '—'} / {s['second'] or '—'}"],
            ["切换到再命中", f"{s['hit_delay']} 帧" if s["switched"] and s["hit_delay"] else "—"],
            ["累计承伤", f"{s['loss']:g} HP"],
        ]
        answer.append(
            dict(
                stage=stage,
                id=t["id"],
                p=t["policy"],
                split=t["split"],
                route=s["route"],
                lead=t["lead"],
                title=title,
                focus=focus,
                note=note,
                cards=cards,
                file=f"../{stage}/" + t["file"],
                loss=int(s["loss"]),
                live=[simplify(f, t["slot"]) for f in live],
                sim=[simplify(f, p["slot"]) for f in [p["initial"], *p["frames"]]],
                ev=ev,
            )
        )
    return answer


def render(folder, batches):
    records = []
    examples = []
    for stage, pack in batches.items():
        records.extend(collect(stage, *pack))
    for i, r in enumerate(records):
        r["i"] = i
    for label, predicate in [
        ("前摇中接战", lambda t: t["stage"] == "first" and t["id"] == 13),
        (
            "四帧内切换",
            lambda t: (
                t["p"] == "candidate"
                and t["stage"] == "final"
                and t["route"] == "switch"
                and t["focus"] % 4
                and not t["loss"]
            ),
        ),
        ("非优先先死", lambda t: t["route"] == "other_first" and t["p"] == "frozen"),
        ("同帧双杀", lambda t: t["route"] == "same_tick" and t["p"] == "candidate"),
        ("候选失分", lambda t: t["p"] == "candidate" and t["stage"] == "final" and t["loss"]),
        ("提前 16 帧", lambda t: t["lead"] and t["p"] == "frozen" and "new-cold1" in t["title"]),
        ("长冷却", lambda t: t["stage"] == "cold" and t["p"] == "candidate" and t["loss"]),
        ("准备异常", lambda t: t["route"] == "no_kill"),
    ]:
        ex = next((r for r in records if predicate(r)), None)
        if ex:
            examples.append([ex["i"], label])
    body = Path(__file__).with_name("replay5.html").read_text(encoding="utf8")
    body = body.replace("__EXAMPLES__", json.dumps(examples, ensure_ascii=False))
    payload = json.dumps(
        records, ensure_ascii=False, separators=(",", ":"), allow_nan=False
    ).replace("<", "\\u003c")
    (folder / "replay.html").write_text(
        body.replace("__DATA__", payload), encoding="utf8", newline="\n"
    )
    print("replay", len(records), examples)


def learning(folder):
    g = Figure(827)
    g.text(48, 45, "SKULGYM   /   V5.0       +       CUDA   •   PPO", 16, TEAL, 1)
    g.text(48, 96, "双目标训练中的生存与效率", 36, INK, 1)
    g.text(
        48,
        135,
        "每个点对应 224 个验证任务。横轴为 PPO 更新次数。圆点标出各组最终保留的检查点。",
        18,
        MUTED,
    )
    data = csvread(folder / "training.csv")
    versions = csvread(folder / "validation.csv")
    colors = [TEAL, BLUE, AMBER, "#8748a6"]
    for j, v in enumerate(versions):
        g.dot(61 + j * 296, 174, colors[j])
        g.text(
            76 + j * 296,
            180,
            ("原 72 维" if v["extra"] == "False" else "额外 8 维") + " · " + v["seed"],
            17,
            colors[j],
        )
    base = read(OUT / "selection.json")["baseline"]
    for j, (key, name) in enumerate(
        [
            ("clean", "无伤双杀局数"),
            ("loss", "累计承伤 / HP"),
            ("miss", "空挥次数"),
            ("median", "双杀帧中位数"),
        ]
    ):
        x = 48 + (j % 2) * 600
        y = 204 + (j // 2) * 284
        g.box(x, y, 584, 270)
        g.text(x + 25, y + 37, name, 20, INK, 1)
        g.text(x + 551, y + 36, "V4.1   " + str(base[key]), 16, MUTED, 0, "end")
        series = [
            [
                (int(t["update"]), float(t["val_" + key]))
                for t in data
                if t["run"] == v["run"] and t["val_" + key]
            ]
            for v in versions
        ]
        values = [p for s in series for _, p in s] + [base[key]]
        low = max(0, int(min(values) // 5) * 5 - 2)
        high = int(max(values) // 5 + 1) * 5

        def pos(z, top=y, lo=low, hi=high):
            return top + 215 - 151 * (z - lo) / (hi - lo)

        for val in (low, (low + high) // 2, high):
            g.text(x + 55, pos(val) + 5, str(val), 14, MUTED, 0, "end")
            g.line(x + 66, pos(val), x + 546, pos(val), "#d9e2eb")
        for num in (1, 6, 12, 18, 24, 30, 36):
            g.text(x + 65 + num * 13.4, y + 243, str(num), 14, MUTED, 0, "middle")
        for points, c, v in zip(series, colors, versions, strict=True):
            prev = None
            for step, val in points:
                xy = (x + 65 + step * 13.4, pos(val))
                if prev:
                    g.line(*prev, *xy, c)
                g.dot(*xy, c, 5 if step == int(v["update"]) else 2.4)
                prev = xy
    g.text(
        48,
        802,
        "相同训练预算。两种特征设置从冻结的 V4.1 参数开始，先模仿离线示范，再做小规模 PPO 更新。",
        17,
        MUTED,
    )
    g.save(folder / "learning.svg")


def overview(folder):
    stats = read(folder / "summary.json")
    g = Figure(903)
    g.text(48, 48, "SKULGYM    /    V5.0       +       TWO-TARGET TRANSFER", 16, TEAL, 1)
    g.text(48, 99, "优先目标死亡后，冻结策略能否接着击杀另一只树精？", 34, INK, 1)
    g.text(
        48, 137, "同一房间 · 出生时绑定两个 ID · 规则自动切换 · 首杀后保留历史与动作节奏", 19, MUTED
    )
    s = stats["live/first/frozen/all"]
    for k, (title, stat) in enumerate(
        [
            ("首轮真机双杀", f"{s['kill']} / {s['n']}"),
            ("切换后再次命中", f"{s['follow']} / {s['switched']}"),
            ("切换到再命中中位数", f"{s['hit_median']:g} 帧"),
            ("切换后累计受伤", f"{s['after_switch']:g} HP"),
        ]
    ):
        x = 47 + k * 300
        g.box(x, 165, 285, 115)
        g.text(x + 22, 201, title, 18, MUTED)
        g.text(x + 22, 254, stat, 35, TEAL, 1)
    g.box(47, 304, 1186, 258)
    g.text(72, 345, "候选独立盲测　/　全部预分配回合", 22, INK, 1)
    for x, txt in zip(
        [77, 336, 503, 673, 851, 1050],
        ["控制策略", "双杀", "无伤", "承伤 HP", "中位 / P95 帧", "空挥 / 判定"],
        strict=True,
    ):
        g.text(x, 389, txt, 17, MUTED)
    for j, k in enumerate(("candidate", "frozen", "guard")):
        a = stats["live/final/" + k + "/all"]
        y = 432 + j * 46
        for x, v in zip(
            [77, 336, 503, 673, 851, 1050],
            [
                NAMES[k],
                f"{a['kill']}/{a['n']}",
                f"{a['clean']}/{a['n']}",
                f"{a['loss']:g}",
                f"{a['median']:g} / {a['p95']:g}",
                f"{a['miss']}/{a['casts']}",
            ],
            strict=True,
        ):
            g.text(x, y, v, 20, TEAL if j == 0 else INK, j == 0)
    g.box(47, 585, 1186, 220)
    g.text(72, 630, "长冷却回归　/　冻结 V4.1 的真机无伤双杀", 22, INK, 1)
    for j, k in enumerate(("normal", "early")):
        a = stats[f"live/legacy/{k}/cold8"]
        y = 689 + 62 * j
        g.text(73, y, ("原时刻接管", "提前 16 帧")[j], 18, INK, 1)
        g.box(271, y - 20, 554, 21, "#e1e9ef", 5)
        g.box(271, y - 20, a["clean"] * 554 / a["n"], 21, BLUE if not j else TEAL, 5)
        g.text(868, y, f"{a['clean']} / {a['n']}", 20, INK, 1)
        g.text(1020, y, f"承伤 {a['loss']:g} HP", 18, INK)
    g.text(
        49,
        847,
        "每组按各自分母计分。击杀用时只统计成功局。提前组计入新增 16 帧内的伤害，两组在相同世界时刻截止。",
        17,
        MUTED,
    )
    g.text(
        49,
        879,
        "确定性切换不等于网络自主选敌。两只绑定树精死亡后，仍需独立核对波次、敌人总数与出口。",
        17,
        AMBER,
    )
    g.save(folder / "overview.svg")
