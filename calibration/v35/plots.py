"""Portable, dependency-free figures from observed counters and recorded logits."""

import csv
import json

from score import csv_file
from seal import DATA, read

LABELS = {"uniform": "均匀随机", "fixed": "固定时序", "rule": "距离规则", "ppo": "SkulAgent"}
INK = "#12283D"
TEAL = "#007A70"
BLUE = "#4452AD"
ORANGE = "#BD5328"
MUTE = "#51667B"
GRID = "#D8E3E6"


def render(folder):
    tr = DATA / "training"
    train = [json.loads(row) for row in (tr / "learning.jsonl").read_text().splitlines()]
    csv_file(
        folder / "learning.csv",
        [
            {k: r.get(k) for k in train[0] if k not in ("valid_first", "valid_outcomes")}
            for r in train
        ],
    )
    chosen = read(tr / "chosen.json")["update"]
    summary = read(folder / "summary.json")
    results = summary["results"]
    with (folder / "groups.csv").open(encoding="utf-8-sig") as f:
        groups = list(csv.DictReader(f))
    lines = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1400" height="1010" viewBox="0 0 1400 1010" font-family="Microsoft YaHei, sans-serif">'
    ]

    def rect(x, y, w, h, fill, r=0):
        lines.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{fill}"/>')

    def text(x, y, value, size=16, col=INK, weight=400, align="start"):
        lines.append(
            f'<text x="{x}" y="{y}" fill="{col}" font-size="{size}" font-weight="{weight}" text-anchor="{align}">{value}</text>'
        )

    def line(x1, y1, x2, y2, col=GRID, width=1, dash="none"):
        lines.append(
            f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{col}" stroke-width="{width}" stroke-dasharray="{dash}"/>'
        )

    def circle(x, y, r, col):
        lines.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{col}"/>')

    def curve(pts, col):
        lines.append(
            '<polyline fill="none" stroke="'
            + col
            + '" stroke-width="3.5" stroke-linejoin="round" points="'
            + " ".join(f"{x:.3f},{y:.3f}" for x, y in pts)
            + '"/>'
        )

    rect(0, 0, 1400, 1010, "#EFF4F6")
    text(46, 44, "SKULGYM   /   V3.5      •      TRANSFER  01", 17, TEAL, 700)
    text(44, 96, "第一次迁移  /  接近指定树精并先手命中", 36, INK, 700)
    text(
        46,
        133,
        "普通难度  ·  第一章 05 房  ·  9 个留出起点  ·  每种策略每个起点重复 5 次",
        17,
        MUTE,
    )
    text(1350, 78, "45 / 45", 44, TEAL, 700, "end")
    text(1350, 113, "冻结策略真机成功", 16, MUTE, 500, "end")
    rect(40, 167, 649, 337, "white", 17)
    rect(710, 167, 650, 337, "white", 17)
    text(68, 207, "严格成功率", 22, INK, 700)
    for j, (name, col) in enumerate((("模拟", BLUE), ("真机", TEAL))):
        rect(485 + j * 91, 193, 18, 12, col, 3)
        text(512 + j * 91, 205, name, 15, MUTE)
    for j, (code, name) in enumerate(LABELS.items()):
        y = 257 + 60 * j
        text(69, y + 5, name, 16, INK, 700)
        for k, (side, color) in enumerate((("sim", BLUE), ("live", TEAL))):
            val = results[side][code]
            top = y - 19 + 21 * k
            rect(186, top, 320, 14, "#EAF0F4", 4)
            rect(186, top, val["rate"] * 320, 14, color, 4)
            text(522, top + 13, f"{val['success']:02} / 45", 14, color, 700)
            text(654, top + 13, f"{val['rate']:.1%}", 15, color, 700, "end")
    text(740, 207, "PPO 根据距离改变出手时机", 22, INK, 700)
    text(740, 239, "横轴为目标相对 x，纵轴为真机首次出招帧。每点为一组中位数。", 15, MUTE)
    for tick in (0, 12, 24, 36):
        y = 441 - tick * 4.3
        line(786, y, 1326, y)
        text(772, y + 5, tick, 14, MUTE, 400, "end")
    for tick in (-1, 0, 1, 2, 3, 4, 5):
        x = 806 + (tick + 1) * 84
        line(x, 270, x, 441)
        text(x, 467, tick, 14, MUTE, 400, "middle")
    line(786, 441 - 21 * 4.3, 1326, 441 - 21 * 4.3, ORANGE, 2, "6 5")
    text(797, 441 - 21 * 4.3 - 10, "固定策略第 21 帧出招", 14, ORANGE, 600)
    for r in groups:
        if r["source"] == "live" and r["policy"] == "ppo":
            x = 806 + (1 + float(r["dx"])) * 84
            y = 441 - float(r["median_first_attack"]) * 4.3
            circle(x, y, 5.5, TEAL)
    rect(40, 524, 1320, 395, "white", 17)
    text(70, 567, "训练曲线", 22, INK, 700)
    text(222, 566, "1,024 个并行环境  ·  每次更新 32,768 个决策  ·  竖线标记入选检查点", 16, MUTE)
    for j, (key, title, col, lo, hi) in enumerate(
        [
            ("success", "采样回合成功率", TEAL, 0, 1),
            ("entropy", "策略熵 · nat", BLUE, 0, 1.8),
            ("value", "价值损失", ORANGE, 0, max(t["value"] for t in train) * 1.05),
        ]
    ):
        left = 126 + 421 * j
        text(left - 50, 619, title, 17, col, 700)
        for k in range(5):
            y = 854 - 48 * k
            val = lo + (hi - lo) * k / 4
            line(left, y, left + 339, y)
            text(
                left - 9,
                y + 4,
                f"{val:.0%}" if j == 0 else f"{val:.2f}" if j == 1 else f"{val:.3f}",
                13,
                MUTE,
                400,
                "end",
            )
        for t in (1, 24, 48, 72, 96):
            x = left + 339 * (t - 1) / 95
            text(x, 883, t, 13, MUTE, 400, "middle")
        pos = left + 339 * (chosen - 1) / 95
        line(pos, 647, pos, 855, "#8A9AAA", 1.5, "5 4")
        text(pos, 639, f"#{chosen}", 13, INK, 600, "middle")
        curve(
            [
                (left + 339 * (t["update"] - 1) / 95, 854 - (t[key] - lo) / (hi - lo) * 192)
                for t in train
            ],
            col,
        )
    text(
        46,
        961,
        "真机与模拟器均按首次有效扣血计分。PPO 和规则策略同为全胜，结果只覆盖这个房间的短任务。",
        17,
        INK,
    )
    text(1353, 961, "9 STARTS   /   180 LIVE RUNS", 14, MUTE, 700, "end")
    lines.append("</svg>")
    (folder / "learning.svg").write_text("".join(lines), encoding="utf8")
    return groups


if __name__ == "__main__":
    render(DATA / "results")
