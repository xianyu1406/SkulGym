"""Two publication figures, derived directly from archived CSV values."""

from common54 import *
from plot52 import Figure


def draw():
    dest = OUT / "charts"
    data = {(r["phase"], r["arm"]): r for r in csvread(OUT / "results/overall.csv")}
    muted = "#506782"
    ink = "#163653"
    green = "#007668"
    blue = "#2862b0"
    amber = "#b95020"
    f = Figure(1260, 720)
    f.label(44, 48, "SKULGYM    /    5.4          REAL-WORLD TRANSFER", 17, green, 700)
    f.label(44, 99, "保留冲刺保护能减少受伤，远程优先要看追击成本", 34, ink, 700)
    f.label(
        44,
        139,
        "两个独立的真机对照，各含 20 个起点，每种控制器 60 局。柱长表示各组累计承伤，数字越低越好。",
        18,
        muted,
    )
    for side, (panel, title, arms, scale) in enumerate(
        [
            (
                "A",
                "防御策略  /  06 与 24 房",
                [
                    ("urgent", "无弹幕修正"),
                    ("rule", "规则"),
                    ("rule_hold", "规则 + 暂缓"),
                    ("neural", "网络"),
                    ("neural_hold", "网络 + 暂缓"),
                ],
                180,
            ),
            (
                "B",
                "战术选敌  /  29、06 与 24 房",
                [
                    ("near", "固定近端"),
                    ("nearest_live", "实时最近"),
                    ("manual", "人工评分"),
                    ("ranged", "远程优先"),
                    ("tuned", "搜索评分"),
                ],
                540,
            ),
        ]
    ):
        x = 40 + side * 600
        f.box(x, 174, 580, 476, "white", 16)
        f.label(x + 24, 222, panel + "    " + title, 22, ink, 700)
        for p, label in [(24, "控制器"), (181, "累计损失 HP"), (413, "三杀"), (501, "无伤")]:
            f.label(x + p, 274, label, 16, muted, 700)
        for i, (name, label) in enumerate(arms):
            row = data[panel, name]
            y = 334 + 64 * i
            loss = int(float(row["loss"]))
            color = (
                amber
                if int(row["win"]) < 60
                else green
                if name in ("rule_hold", "nearest_live")
                else blue
            )
            f.label(x + 24, y, label, 18, ink)
            f.box(x + 180, y - 16, 157, 16, "#e7edf3", 4)
            f.box(x + 180, y - 16, 157 * loss / scale, 16, color, 4)
            f.label(x + 352, y, loss, 18, color, 700)
            f.label(x + 421, y, row["win"], 19, ink, 700)
            f.label(x + 510, y, row["clean"], 19, ink, 700)
    f.label(
        44,
        690,
        "A 横轴上限 180 HP，B 横轴上限 540 HP。橙色两组各有 12 次超时，均发生在存在可选高台目标的 06 房。",
        17,
        muted,
    )
    f.save(dest / "control.svg")
    f = Figure(1260, 630)
    f.label(44, 48, "SKULGYM    /    5.4          VALIDATION", 17, green, 700)
    f.label(44, 98, "相同验证集下，扩大搜索没有改变最终入选参数", 34, ink, 700)
    f.label(
        44,
        136,
        "左图每代 3 个种子冠军的平均无伤率。右图按训练步数绘制辅助网络的验证总代价。两图均不使用真机盲测成绩。",
        17,
        muted,
    )
    val = csvread(OUT / "extended/validation.csv")
    curve = csvread(OUT / "critic/curve.csv")
    for index, title in enumerate(("每代验证无伤率  /  %", "分支代价网络  /  总代价")):
        x = 40 + 600 * index
        f.box(x, 163, 580, 400, "white", 16)
        f.label(x + 24, 205, title, 20, ink, 700)
        if index == 0:
            sets = [
                (
                    m,
                    c,
                    [
                        np.mean(
                            [
                                100 * int(o["clean"]) / int(o["n"])
                                for o in val
                                if o["method"] == m and int(o["generation"]) == j
                            ]
                        )
                        for j in range(30)
                    ],
                )
                for m, c in [("random", blue), ("cma", green)]
            ]
            labels = [(i, i) for i in (0, 5, 10, 15, 20, 25, 29)]
        else:
            sets = [("MLP", blue, [float(r["validation"]) for r in curve])]
            labels = [(i, curve[i]["step"]) for i in (0, 2, 5, 8, 11)]
        vals = [n for _, _, ns in sets for n in ns]
        lo = math.floor(min(vals)) - 1
        hi = lo + 4 * math.ceil((max(vals) - lo + 1) / 4)
        for j in range(5):
            y = 476 - 55 * j
            f.box(x + 66, y, 480, 1, "#dfe8eb")
            f.label(x + 18, y + 5, round(lo + (hi - lo) * j / 4), 14, muted)
        for k, (m, c, ns) in enumerate(sets):
            f.label(x + 360 + k * 100, 205, m, 16, c, 700)
            xx = lambda i: x + 73 + i * 464 / (len(ns) - 1)
            points = [(xx(i), 476 - 220 * (y - lo) / (hi - lo)) for i, y in enumerate(ns)]
            d = " ".join(f"{u},{v}" for u, v in points)
            f.s.append(f'<polyline points="{d}" stroke="{c}" stroke-width="2.5" fill="none"/>')
            for i, (u, v) in enumerate(points):
                f.box(u - 3, v - 3, 6, 6, c, 2)
            if index:
                u, v = points[2]
                f.box(u - 5, v - 5, 10, 10, amber, 2)
                f.label(u - 20, v - 14, "第 60 步", 15, amber, 700)
        for i, t in labels:
            f.label(xx(i) - 8, 508, t, 14, muted)
        f.label(x + 250, 541, "代号（从 0 起）" if not index else "优化步", 15, muted)
    f.label(
        44,
        603,
        "评分参数按三杀、无伤、损失和效率依次选择。辅助网络只作离线研究，未接入正式真机控制。",
        17,
        muted,
    )
    f.save(dest / "learning.svg")


if __name__ == "__main__":
    draw()
