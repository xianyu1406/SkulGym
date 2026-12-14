"""Render report figures solely from saved tables. SVGs need no network access."""

from common52 import *
from tables52 import NAMES
import html


class Figure:
    def __init__(self, w, h):
        self.s = [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}"><rect width="100%" height="100%" fill="#f1f5f8"/>'
        ]

    def box(self, x, y, w, h, color, r=0):
        self.s.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>')

    def label(self, x, y, msg, size=18, color="#1c354b", weight=400):
        self.s.append(
            f'<text font-family="Microsoft YaHei" font-weight="{weight}" font-size="{size}" x="{x}" y="{y}" fill="{color}">{html.escape(str(msg))}</text>'
        )

    def save(self, p):
        p.parent.mkdir(exist_ok=True, parents=True)
        p.write_text("".join(self.s) + "</svg>", encoding="utf8")


def draw(root):
    rows = {
        q["arm"]: q
        for q in csvread(OUT / "results/total.csv")
        if q["domain"] == "live" and q["phase"] == "exam"
    }
    green = "#007b70"
    coral = "#c15a26"
    muted = "#546779"
    blue = "#235fb0"
    fig = Figure(1280, 740)
    fig.label(46, 48, "SKULGYM   /   5.2      ·      LIVE TRANSFER", 17, green, 700)
    fig.label(46, 100, "三只目标都死亡，期间有多少次真正的三方威胁？", 34, weight=700)
    fig.label(
        46,
        139,
        "18 个起点 × 3 次重复 × 5 种控制器。首杀前，三只同时处于前摇且方向和距离均能覆盖玩家，计为三方覆盖。",
        18,
        muted,
    )
    fig.box(42, 164, 1196, 354, "white", 16)
    for x, label in [
        (68, "控制器"),
        (271, "无伤三杀 / 全部分配"),
        (738, "三杀 / 有效"),
        (895, "三方覆盖"),
        (1027, "其中无伤"),
        (1141, "总损血"),
    ]:
        fig.label(x, 205, label, 16, muted, 700)
    for i, k in enumerate(("near", "nearest_live", "urgent", "all", "masked")):
        r = rows[k]
        y = 248 + 56 * i
        fig.label(68, y, NAMES[k], 17, weight=700)
        fig.box(271, y - 15, 342, 17, "#e7eef5", 4)
        fig.box(
            271,
            y - 15,
            342 * int(r["clean"]) / 54,
            17,
            green if k in ("urgent", "all") else blue,
            4,
        )
        fig.label(637, y, r["clean"] + "/54", 19, weight=700)
        fig.label(746, y, r["win"] + "/" + r["valid"])
        fig.label(924, y, r["strict"])
        fig.label(1053, y, r["strict_clean"])
        fig.label(1155, y, int(float(r["loss"])), 18, coral, 700)
    for i, (a, b, c) in enumerate(
        [
            ("261 / 270", "有效接管全部完成三杀", "9 局准备失败，仍保留在分母"),
            ("22 / 30", "三方同时覆盖时无伤三杀", "仅 3 局三只均有实际接触"),
            ("358 / 448 HP", "额外敌人造成的有效承伤", "其中 284 HP 来自 ForestKeeper"),
        ]
    ):
        x = 42 + i * 405
        fig.box(x, 540, 386, 154, "#ffffff", 12)
        fig.label(x + 23, 590, a, 30, [blue, green, coral][i], 700)
        fig.label(x + 23, 630, b, 18, weight=700)
        fig.label(x + 23, 665, c, 16, muted)
    fig.label(
        46,
        725,
        "同一策略会改变遭遇威胁的机会。三方覆盖的条件成绩仅作诊断，无法直接比较策略的防御水平。",
        15,
        muted,
    )
    fig.save(root / "live.svg")
    ck = csvread(OUT / "training/checkpoints.csv")
    fig = Figure(1220, 600)
    fig.label(40, 45, "SKULGYM   /   5.2      ·      VALIDATION", 16, green, 700)
    fig.label(40, 97, "从纠错示范到 PPO 微调", 34, weight=700)
    fig.label(
        40,
        135,
        "每个断点使用相同的 777 个模拟验证起点。横轴为保存顺序，标注为各阶段的更新步数。",
        18,
        muted,
    )
    fig.box(40, 159, 1140, 364, "white", 16)
    fig.label(64, 193, "无伤完成数", 16, muted, 700)
    for v in [450, 550, 650, 750]:
        y = 451 - (v - 450) * 0.70
        fig.box(135, y, 994, 1, "#dce6ed")
        fig.label(74, y + 5, v, 15, muted)
    best = read(OUT / "model/selection.json")["best"]["stage"]
    prev = None
    for i, r in enumerate(ck):
        x = 160 + 115 * i
        y = 451 - (int(r["clean"]) - 450) * 0.7
        c = coral if r["stage"] == best else (blue if i < 3 else green)
        if prev:
            fig.s.append(
                f'<line x1="{prev[0]}" y1="{prev[1]}" x2="{x}" y2="{y}" stroke="{c}" stroke-width="3"/>'
            )
        prev = x, y
        fig.box(x - 6, y - 6, 12, 12, c, 6)
        fig.label(x - 16, y - 15, r["clean"], 17, c, 700)
        fig.label(x - 29, 497, r["stage"].upper(), 15, c, 700)
    fig.label(
        43,
        567,
        "第 31 次 PPO 更新与第 25 次均无伤完成 754 局。第 31 次累计损失 175 HP，比第 25 次少 7 HP，入选真机测试。",
        17,
        muted,
    )
    fig.save(root / "training.svg")


if __name__ == "__main__":
    draw(OUT / "charts")
