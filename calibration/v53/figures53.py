"""Computed from the sealed measurements; SVG sources are ordinary UTF-8."""

from common53 import *
from plot52 import Figure
from tables53 import NAMES

GREEN = "#007c6d"
AMBER = "#ae5225"
INK = "#1b344a"
BLUE = "#245fb4"
MUTED = "#50677b"


def pct(x):
    return f"{100 * float(x):.1f}%"


def n(x):
    return int(float(x))


def draw():
    root = OUT / "charts"
    table = csvread(OUT / "results/room.csv")
    rooms = {(int(r["seed"]), r["arm"]): r for r in table if r["phase"] == "exam"}
    allrows = {r["arm"]: r for r in csvread(OUT / "results/total.csv") if r["phase"] == "exam"}
    v = Figure(1250, 704)
    v.label(46, 46, "SKULGYM    /    5.3          REAL-WORLD TRANSFER", 17, GREEN, 700)
    v.label(46, 97, "预警能否减少远程伤害？", 35, INK, 700)
    v.label(
        46,
        135,
        "20 个全新起点，每个控制器 60 次分配。中间条形仅统计 06 房，右侧无伤三杀覆盖两个房间。",
        18,
        MUTED,
    )
    v.box(40, 168, 1170, 350, "white", 16)
    for x, label in [
        (64, "控制器"),
        (265, "06 房 ForestKeeper 累计承伤"),
        (782, "24 房近战损失"),
        (962, "无伤 / 分配"),
        (1107, "P95 帧"),
    ]:
        v.label(x, 206, label, 16, MUTED, 700)
    maximum = max(n(r["keeper"]) for r in allrows.values())
    for i, mode in enumerate(["urgent", "rule", "all", "neural", "masked"]):
        z = allrows[mode]
        y = 256 + i * 55
        if i == 2:
            v.box(63, y - 35, 1117, 1, "#dae3ec")
        loss = n(rooms[(17, mode)]["keeper"])
        color = GREEN if mode in ("neural", "rule") else BLUE
        v.label(64, y, NAMES[mode], 17, INK, 700)
        v.box(265, y - 17, 385, 17, "#e8eef5", 5)
        v.box(265, y - 17, 385 * loss / max(maximum, 1), 17, color, 5)
        v.label(675, y, f"{loss} HP", 17, color, 700)
        v.label(816, y, str(n(rooms[(694, mode)]["melee_loss"])), 18, INK)
        v.label(978, y, f"{z['clean']} / {z['n']}", 18, INK, 700)
        v.label(1110, y, z["p95"], 17)
    for i, mode in enumerate(("rule", "neural")):
        reference = "urgent" if mode == "rule" else "all"
        x = 40 + i * 592
        v.box(x, 540, 578, 120, "white", 12)
        a, b = allrows[mode], allrows[reference]
        v.label(x + 24, 578, NAMES[mode] + "   对照   " + NAMES[reference], 17, MUTED, 700)
        v.label(
            x + 24,
            624,
            f"远程损失 {n(a['keeper']) - n(b['keeper']):+} HP      无伤三杀 {n(a['clean']) - n(b['clean']):+} 局",
            24,
            GREEN,
            700,
        )
    v.label(
        46,
        689,
        "全程承伤按每次正向生命损失累计。接触、伤害和避开轨迹分别计数，未接触不作为无敌帧成功证据。",
        15,
        MUTED,
    )
    v.save(root / "live.svg")
    v = Figure(1210, 570)
    v.label(40, 49, "SKULGYM    /    5.3          CHECKPOINTS", 17, GREEN, 700)
    v.label(40, 100, "短窗修正训练的远程收益和近战代价", 32, INK, 700)
    v.label(
        40,
        138,
        "每个断点独立重跑相同的 1,024 个验证快照，每次推进 48 个物理帧。纵轴为累计损失 HP。",
        17,
        MUTED,
    )
    rows = csvread(OUT / "training/checkpoints.csv")
    for j, (key, label, low, high) in enumerate(
        [("keeper", "投射物伤害", 2800, 4100), ("melee", "近战伤害", 620, 780)]
    ):
        left = 34 + j * 582
        v.box(left, 163, 561, 328, "white", 16)
        v.label(left + 20, 203, label, 19, INK, 700)
        for i in range(4):
            value = low + (high - low) * i / 3
            v.box(left + 70, 433 - i * 62, 463, 1, "#dce5ef")
            v.label(left + 15, 439 - i * 62, round(value), 14, MUTED)
        old = None
        for i, r in enumerate(rows):
            x = left + 87 + i * 71
            y = 433 - 186 * (int(r[key]) - low) / (high - low)
            color = BLUE if i < 3 else GREEN
            if old:
                v.s.append(
                    f'<line x1="{old[0]}" y1="{old[1]}" x2="{x}" y2="{y}" stroke="{color}" stroke-width="3"/>'
                )
            old = x, y
            v.box(x - 5, y - 5, 10, 10, color, 5)
            v.label(x - 17, y - 13, r[key], 15, INK, 700)
            label = r["name"].split("-")
            v.label(x - 24, 469, label[0].upper() + str(int(label[1])), 13, color, 700)
    v.label(
        43,
        535,
        "BC 为模仿学习更新，PPO 为策略更新。快照是局部危险场景，不能用这个分数代替整局成绩。",
        16,
        MUTED,
    )
    v.save(root / "training.svg")


if __name__ == "__main__":
    draw()
