"""Offline report figures from the recorded labels; no external fonts or images."""

from common55 import *
from plot52 import Figure
import html

INK = "#16344b"
G = "#006e64"
B = "#3563af"
A = "#b25022"
M = "#4f6a7e"
LINE = "#dfebf0"
TITLE = {
    "near": "实时最近",
    "budget": "整房评分",
    "student": "新代价网络",
    "no_hold": "取消暂缓",
    "neural_hold": "神经预警",
}


def num(t, k):
    return float(t[k] or 0)


def chart(title, subtitle, height, lab):
    v = Figure(1250, height)
    v.label(40, 44, "SKULGYM    /    5.5         " + lab, 16, G, 700)
    v.label(40, 94, title, 32, INK, 700)
    v.label(40, 132, subtitle, 17, M)
    return v


def outcomes(root, charts):
    allrows = {(t["phase"], t["arm"]): t for t in csvread(root / "health.csv")}
    v = chart(
        "清房与生存需要同时考察",
        "左图为已知房型的完整复测，右图为留出房型首次实战。横条均按零到一百 HP 绘制。",
        640,
        "ROOM TRANSFER",
    )
    for i, (part, name) in enumerate([("K1", "已知房型复测"), ("S1", "留出房型盲测")]):
        left = 35 + i * 600
        v.box(left, 156, 576, 404, "white", 16)
        v.label(left + 22, 200, part + "　" + name, 22, INK, 700)
        for x, t in [
            (23, "选敌"),
            (145, "换房"),
            (237, "成功均值与全分配均值"),
            (486, "损失 / 局"),
        ]:
            v.label(left + x, 242, t, 15, M, 700)
        for j, arm in enumerate(("near", "budget", "student")):
            r = allrows[part, arm]
            n = r["n"]
            y = 299 + 95 * j
            v.label(left + 22, y, TITLE[arm], 18, INK, 700)
            v.label(left + 145, y, r["completed"] + " / " + n, 17)
            v.label(left + 498, y, "%0.1f" % (num(r, "total_loss") / int(n)), 18, A, 700)
            for dy, key, c in [(0, "mean_exit", G), (27, "exit_or_zero", B)]:
                value = num(r, key)
                v.box(left + 238, y + dy - 14, 182, 14, "#edf3f5", 3)
                v.box(left + 238, y + dy - 14, 1.82 * value, 14, c, 3)
                v.label(left + 426, y + dy, "%0.1f" % value if r[key] else "—", 15, c, 700)
        for goal in (70, 85):
            x = left + 238 + goal * 1.82
            v.s.append(
                f'<path d="M{x} 261 V531" stroke="#d1a278" stroke-width="1" stroke-dasharray="3 3"/>'
            )
            v.label(x - 7, 551, goal, 13, A)
    v.label(
        42,
        605,
        "绿色为成功离房的平均剩余 HP，蓝色将失败记为零。虚线是 70 与 85 HP 挑战目标，最右列为所有分配的平均累计承伤。",
        16,
        M,
    )
    v.save(charts / "outcome.svg")


def family(root, charts):
    rows = [q for q in csvread(root / "family.csv") if q["phase"] == "S1"]
    levels = sorted({q["start"] for q in rows})
    v = chart(
        "同一控制器在不同房型的表现",
        "每格来自 5 个自然入房种子。上行为真实换房数，下行为累计承伤和实际奖励到账。",
        670,
        "FAMILY HOLDOUT",
    )
    colors = ["#fae3d3", "#fceacf", "#f6f0d8", "#e3efea", "#d8eeeb", "#bee7db"]
    for i, n in enumerate(levels):
        v.label(287 + i * 252, 187, n, 19, INK, 700)
    for j, arm in enumerate(("near", "budget", "student")):
        y = 206 + j * 136
        v.label(42, y + 65, TITLE[arm], 21, INK, 700)
        for i, n in enumerate(levels):
            r = next(q for q in rows if q["arm"] == arm and q["start"] == n)
            k = int(r["completed"])
            x = 215 + i * 252
            v.box(x, y, 235, 121, colors[k], 12)
            v.label(x + 82, y + 47, f"{k} / 5", 26, G if k >= 3 else A, 700)
            v.label(
                x + 17,
                y + 89,
                f"损失 {int(num(r, 'total_loss'))} HP    奖励 {int(num(r, 'received'))}/{int(num(r, 'eligible'))}",
                16,
                INK,
            )
    v.label(
        42,
        643,
        "奖励分母只含箱子、金币等允许处理的机会。墓碑头骨单列主动放弃。分母为 0 时没有该类证据。",
        16,
        M,
    )
    v.save(charts / "rooms.svg")


def learning(charts):
    rows = csvread(OUT / "learning/curve.csv")
    test = csvread(OUT / "learning/test.csv")
    v = chart(
        "训练目标优先降低整段损失",
        "左图为 384 个验证状态的累计损失。右图为 480 个独立模拟状态的无伤完成数，三种起手采用同一物理快照。",
        605,
        "LEARNED RANKING",
    )
    for x in [36, 636]:
        v.box(x, 164, 578, 364, "white", 15)
    values = [int(q["loss"]) for q in rows]
    lo = min(values) // 20 * 20 - 10
    hi = lo + 4 * math.ceil((max(values) - lo + 10) / 4)
    for i in range(5):
        v.box(108, 464 - i * 58, 470, 1, LINE)
        v.label(52, 469 - i * 58, round(lo + (hi - lo) * i / 4), 15, M)
    for i, (meta, series) in enumerate(group(rows, "seed")):
        color = [G, B, A][i]
        v.label(119 + i * 157, 205, "种子 " + meta["seed"], 16, color, 700)
        pts = []
        for k, r in enumerate(series):
            x = 119 + k * 50
            y = 464 - 232 * (int(r["loss"]) - lo) / (hi - lo)
            pts.append(f"{x},{y}")
            v.box(x - 3, y - 3, 6, 6, color, 2)
            if not i:
                v.label(x - 10, 495, r["step"], 14, M)
        v.s.append(
            '<polyline points="'
            + " ".join(pts)
            + '" fill="none" stroke="'
            + color
            + '" stroke-width="2.5"/>'
        )
    for i, (key, title) in enumerate(
        [
            ("closest", "最近起手"),
            ("lowest_hp_cost", "快速收割"),
            ("utility", "人工评分"),
            ("critic", "V5.4 网络"),
            ("student", "V5.5 网络"),
            ("oracle", "事后最优"),
        ]
    ):
        r = next(t for t in test if t["policy"] == key)
        y = 214 + i * 54
        color = G if key == "student" else M if key == "oracle" else B
        v.label(658, y, title, 17, INK)
        v.box(803, y - 15, 322, 15, "#edf3f6", 4)
        v.box(803, y - 15, 322 * int(r["clean"]) / 480, 15, color, 4)
        v.label(1149, y, r["clean"], 18, color, 700)
    v.label(
        42,
        571,
        "各断点均用同一个验证池选模。事后最优只能离线计算，真机在线策略不接收反事实结果。",
        16,
        M,
    )
    v.save(charts / "learning.svg")


def draw():
    folder = OUT / "charts"
    folder.mkdir(exist_ok=True)
    learning(folder)
    outcomes(OUT / "results", folder)
    family(OUT / "results", folder)


if __name__ == "__main__":
    draw()
