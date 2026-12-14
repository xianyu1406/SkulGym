"""Portable SVG + linked, single-file frame scrubber. Uses only measured CSV rows."""

import argparse
import csv
import json
from pathlib import Path

from records import DATA

INK = "#122D3A"
MID = "#4A6570"
TEAL = "#008675"
ORANGE = "#C15929"
BLUE = "#224CBE"
GRID = "#DDE6E4"


def create(out):
    with (out / "air_chain.csv").open(encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    n = len(rows) - 1
    data = [
        [
            float(r[k])
            for k in ("dx", "dy", "v1_x", "v1_y", "v2_x", "v2_y", "action", "error_x", "error_y")
        ]
        for r in rows
    ]
    marks = [
        (5, "向右起步"),
        (17, "一段跳"),
        (33, "二段跳"),
        (45, "空中冲刺"),
        (69, "恢复移动"),
        (96, "落地"),
    ]
    assert rows[0]["split"] == "holdout" and n == 128 and rows[45]["actionType"] == "Dash"
    assert rows[96]["grounded"] == "1.0" and rows[95]["grounded"] == "0.0"
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1280 896" width="1280" height="896" role="img" aria-label="留出组合动作的真机与两版仿真对比">'
    ]

    def rect(x, y, w, h, color, r=0):
        svg.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" fill="{color}"/>')

    def text(x, y, t, size=15, color=INK, weight=400, align="start"):
        svg.append(
            f'<text x="{x}" y="{y}" font-family="Microsoft YaHei, Noto Sans CJK SC, sans-serif" font-size="{size}" font-weight="{weight}" fill="{color}" text-anchor="{align}">{t}</text>'
        )

    def line(x, y, u, v, col=GRID, sw=1, dash="none"):
        svg.append(
            f'<line x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="{col}" stroke-width="{sw}" stroke-dasharray="{dash}"/>'
        )

    def path(points, col, sw, dash="none"):
        pts = " ".join(f"{x:.2f},{y:.2f}" for x, y in points)
        svg.append(
            f'<polyline points="{pts}" stroke="{col}" fill="none" stroke-width="{sw}" stroke-linecap="round" stroke-linejoin="round" stroke-dasharray="{dash}"/>'
        )

    rect(0, 0, 1280, 896, "#F0F5F3")
    text(40, 38, "SKULGYM    /    V2      •      HOLDOUT    057", 15, TEAL, 700)
    text(40, 82, "从起步到落地，同一条输入轨迹", 32, INK, 700)
    text(40, 113, "普通难度  ·  第一章入口  ·  初始头骨  ·  60 Hz  ·  仅在起点对齐", 16, MID)
    series = [(2, ORANGE, 3.3, "8 6"), (0, TEAL, 6, "none"), (4, BLUE, 2.3, "3 5")]
    for j, (name, col, sw, dash) in enumerate(
        [("真机", TEAL, 6, "none"), ("第一版", ORANGE, 3.3, "8 6"), ("校准版", BLUE, 2.3, "3 5")]
    ):
        pos = 823 + 141 * j
        line(pos, 78, pos + 38, 78, col, sw, dash)
        text(pos + 48, 84, name, 17, col, 700)
    rect(36, 140, 812, 400, "#FFFFFF", 18)
    rect(868, 140, 376, 400, INK, 18)
    text(62, 181, "脚底轨迹", 20, INK, 700)
    text(819, 181, "横、纵轴均为相对起点的游戏单位", 14, MID, 400, "end")
    for j in range(7):
        x = 97 + 116 * j
        line(x, 208, x, 490)
        text(x, 516, 2 * j, 14, MID, 400, "middle")
    for j in range(6):
        y = 490 - 56 * j
        line(97, y, 811, y)
        text(82, y + 5, j, 14, MID, 400, "end")

    def xy(r, k):
        return (97 + 58 * r[k], 490 - 56 * r[k + 1])

    for k, col, w, dash in series:
        path([xy(r, k) for r in data], col, w, dash)
    for j, (i, t) in enumerate(marks):
        x, y = xy(data[i], 0)
        svg.append(
            f'<circle cx="{x}" cy="{y}" r="5" fill="white" stroke="{TEAL}" stroke-width="2.5"/>'
        )
        lx, ly = [(120, 438), (239, 461), (162, 335), (238, 235), (481, 228), (553, 476)][j]
        line(x, y - 6, lx if j != 1 else lx - 28, ly + 5, "#57968C", 1)
        text(lx, ly, f"{i}  {t}", 14, TEAL, 700, "middle")
    text(789, 471, "V1 落点", 14, ORANGE, 700, "end")
    text(895, 184, "落地对照", 21, "#FFFFFF", 700)
    land = [
        next(j for j, r in enumerate(rows) if j > 45 and int(float(r[k])) == 1)
        for k in ("grounded", "v1_ground", "v2_ground")
    ]
    for x, t in [(895, "来源"), (1074, "帧号"), (1214, "水平位置")]:
        text(x, 226, t, 15, "#A7C3CD", 400, "start" if x == 895 else "end")
    for j, (name, col) in enumerate(
        [("真机", "#79F4D7"), ("第一版", "#FFB589"), ("校准版", "#A6C8FF")]
    ):
        y = 266 + 44 * j
        line(895, y - 26, 1214, y - 26, "#34505E")
        text(895, y, name, 17, col, 700)
        text(1074, y, land[j], 18, "#FFFFFF", 700, "end")
        text(1214, y, f"{data[land[j]][2 * j]:.5f}", 18, "#FFFFFF", 700, "end")
    text(895, 410, "校准后落地时差", 15, "#A7C3CD")
    text(895, 464, f"{abs(land[2] - land[0])} 帧", 40, "#79F4D7", 700)
    text(895, 506, f"落点误差   {abs(data[land[0]][0] - data[land[2]][4]):.6f} 单位", 16, "#FFFFFF")
    for axis in range(2):
        x0 = 36 + 614 * axis
        rect(x0, 559, 594, 266, "white", 18)
        text(x0 + 22, 596, ["水平位移  x", "垂直位移  y"][axis], 18, INK, 700)
        text(x0 + 564, 596, "物理帧", 14, MID, 400, "end")
        top = [13, 5][axis]
        for j in range(0, n + 1, 32):
            x = x0 + 53 + j * 4
            line(x, 620, x, 784)
            text(x, 808, j, 13, MID, 400, "middle")
        for v in [0, 4, 8, 12] if axis == 0 else [0, 1, 2, 3, 4, 5]:
            y = 784 - v / top * 154
            line(x0 + 53, y, x0 + 565, y)
            text(x0 + 40, y + 5, v, 13, MID, 400, "end")
        for k, col, w, dash in series:
            path(
                [(x0 + 53 + i * 4, 784 - r[k + axis] / top * 154) for i, r in enumerate(data)],
                col,
                w,
                dash,
            )
        svg.append(
            f'<line id="cursor{axis}" x1="{x0 + 233}" x2="{x0 + 233}" y1="619" y2="784" stroke="#71808D" stroke-dasharray="3 3"/>'
        )
    text(
        40, 861, "真机与校准版的曲线几乎重合。蓝色虚线叠加在绿色实线上，橙色虚线为第一版。", 15, MID
    )
    text(1242, 861, "AIR CHAIN   /   128 FRAMES", 14, TEAL, 700, "end")
    svg.append("</svg>")
    graphic = "".join(svg)
    (out / "trajectory.svg").write_text(graphic, encoding="utf8")
    html = """<!DOCTYPE html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SkulGym · 逐帧对照</title><style>
body{margin:0 auto;max-width:1120px;background:#f0f5f3;color:#122d3a;font:16px "Microsoft YaHei",sans-serif}
svg{width:100%;height:auto;display:block}aside{margin:0 2.8% 30px;background:white;border-radius:16px;padding:18px 24px}
label{display:flex;align-items:center;gap:20px}input{flex:1;accent-color:#008675}button{cursor:pointer;background:#122d3a;color:white;border:none;border-radius:6px;padding:8px 16px;font:inherit}
output{display:block;font-variant-numeric:tabular-nums;margin-top:14px;line-height:1.7}
</style>GRAPHIC<aside><label><button id="prev">−1</button><input type="range" min="0" max="128" id="slider" value="45"><button id="next">+1</button></label>
<output id="read"></output></aside><script>
const data=DATA, el=id=>document.getElementById(id), bar=el('slider')
function draw(){
 const i=+bar.value, a=data[i], pt=j=>a[j].toFixed(6)+' / '+a[j+1].toFixed(6)
 el('read').textContent='帧 '+i+'　动作 '+a[6]+'　真机 '+pt(0)+'　V1 '+pt(2)+'　V2 '+pt(4)+'　偏差 '+pt(7)
 for(let k=0;k<2;k++)for(let x of ['x1','x2'])el('cursor'+k).setAttribute(x,89+614*k+i*4)
}
bar.oninput=draw
el('prev').onclick=()=>{bar.stepDown();draw()}
el('next').onclick=()=>{bar.stepUp();draw()}
draw()</script></html>"""
    (out / "trajectory.html").write_text(
        html.replace("GRAPHIC", graphic).replace("DATA", json.dumps(data)), encoding="utf8"
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=DATA)
    create(p.parse_args().out)
