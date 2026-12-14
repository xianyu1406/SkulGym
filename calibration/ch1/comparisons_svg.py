"""Inline evidence charts. No raster assets, game artwork or network access."""

from basech import *
from inspectch import sample
from html import escape


def title(v):
    return escape(str(v))


def label(x, y, v, color="#153950", size=14, anchor="start", bold=450):
    return f'<text x="{x:.2f}" y="{y:.2f}" font-weight="{bold}" fill="{color}" font-size="{size}" text-anchor="{anchor}">{title(v)}</text>'


def box(x, y, w, h, c, roundness=0):
    return f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{c}" rx="{roundness}"/>'


def gate(name):
    outcome = read(LOG / "results" / name / "gate.json")
    method = read(lockfile(name))["candidate"]
    out = [
        '<svg viewBox="0 0 820 426" role="img" aria-label="冻结基线与候选按项目的实际成功比例">',
        box(0, 0, 820, 426, "#f3f7f9", 12),
    ]
    out.append(label(24, 30, name + "　全分配成功比例", size=18, bold=700))
    out.append(label(428, 29, "■  A 基线", "#577692", 14))
    out.append(label(556, 29, "■  " + method, "#007965", 14))
    for i, (k, caption, minimum) in enumerate(
        [
            ("historical", "历史回归", 5),
            ("fall", "避险困难", 4),
            ("lower", "下降困难", 4),
            ("untrained", "单房留出", 9),
            ("pair", "连续两房", 5),
        ]
    ):
        result = outcome[k]
        yy = 70 + i * 63
        n = result["n"]
        out.append(label(24, yy + 14, caption, bold=600))
        out.append(
            label(
                796,
                yy + 14,
                "通过" if result["passed"] else "未过",
                "#057a63" if result["passed"] else "#b64925",
                14,
                "end",
                600,
            )
        )
        for h, key in enumerate(("baseline", "candidate")):
            y = yy + h * 20 - 8
            count = int(result[key]["success"])
            out.append(box(131, y, 520, 13, "#dde8ec", 3))
            out.append(box(131, y, 520 * count / n, 13, "#577692" if h == 0 else "#007965", 3))
            out.append(label(719, y + 11, f"{count}/{n}", size=13, anchor="end", bold=600))
        out.append(box(131 + 520 * minimum / n, yy - 13, 2, 42, "#c07833"))
    out.append(
        label(
            22,
            391,
            "橙线只标示最低成功数。每房下限、覆盖、基线相对表现和死亡数也会独立影响判定。",
            "#405d71",
            13,
        )
    )
    out.append(label(22, 411, "07 号房的单独回退复测见表。", "#405d71", 13))
    return "".join(out) + "</svg>"


def pair(name, kind):
    rows = csvread(LOG / "results" / name / "episodes.csv")
    points = [
        q for q in rows if q["room"].startswith(kind + "(") and q["panel"] in ("lower", "fall")
    ]
    seed = points[0]["seed"]
    group = sorted((r for r in points if r["seed"] == seed), key=lambda r: r["arm"] != "A")
    assert len(group) == 2
    ids = [int(r["id"]) for r in group]
    paths = []
    all_x = []
    all_y = []
    for i in ids:
        trail = []
        hp = []
        ground = []
        for t, s, d, e in sample(name, i, None):
            if e["transition"]:
                break
            x, y = s["footX"], s["footY"]
            all_x.append(x)
            all_y.append(y)
            if t % 4 == 0:
                trail.append((x, y))
            if e["loss"]:
                hp.append((x, y, e["loss"]))
            if s["grounded"] and t % 6 == 0:
                ground.append((x, y))
        paths.append((trail, hp, ground))
    if not all_x or not all_y:
        return ""
    xa, xb = min(all_x) - 1.5, max(all_x) + 1.5
    ya, yb = min(all_y) - 1.5, max(all_y) + 1.5
    mag = min(358 / max(xb - xa, 0.1), 253 / max(yb - ya, 0.1))
    out = [
        '<svg viewBox="0 0 820 369" role="img" aria-label="同起点足底轨迹与受伤位置比较">',
        box(0, 0, 820, 369, "#f3f7f9", 12),
    ]
    out.append(label(17, 24, f"{name}　{kind} 房首对登记起点　·　种子 {seed}", size=15, bold=700))
    for i, (path, hp, ground) in enumerate(paths):
        x0 = 14 + 403 * i
        info = group[i]
        label_text = (
            info["arm"]
            + "　#"
            + str(ids[i])
            + "　"
            + ("通过" if info["success"] == "1" else "未过")
            + "　扣血 "
            + str(round(float(info["loss"])))
            + " HP"
        )
        out.append(box(x0, 40, 388, 280, "#e4eef0", 7))
        out.append(label(x0 + 9, 62, label_text, size=14, bold=700))
        sx = lambda x: x0 + 192 + (x - (xa + xb) / 2) * mag
        sy = lambda y: 194 - (y - (ya + yb) / 2) * mag
        for y in range(math.ceil(ya), math.floor(yb), 5):
            out.append(box(x0 + 8, sy(y), 373, 0.65, "#c7d7dc"))
        for x, y in ground:
            out.append(box(sx(x) - 2.6, sy(y) + 1.4, 5.2, 2.4, "#6b8390"))
        coords = " ".join(f"{sx(x):.2f},{sy(y):.2f}" for x, y in path)
        color = "#45688e" if i == 0 else "#007963"
        out.append(
            f'<polyline points="{coords}" stroke="{color}" stroke-width="1.8" fill="none" opacity=".89"/>'
        )
        for x, y, v in hp:
            out.append(
                f'<circle cx="{sx(x):.2f}" cy="{sy(y):.2f}" r="{2.0 + min(6, v * 0.50):.2f}" fill="#df4d27" fill-opacity=".6" stroke="#963b2e" stroke-width=".5"><title>扣血 {v}</title></circle>'
            )
        for (x, y), color in zip((path[0], path[-1]), ("#1c8a4c", "#233954")):
            out.append(box(sx(x) - 4, sy(y) - 4, 8, 8, color, 2))
    out.append(
        label(
            18,
            342,
            "线为每四帧采样的足底轨迹，灰色为实际接地位置，橙点为实扣血事件。方块由绿色起点至深色终点。",
            "#405d71",
            12,
        )
    )
    out.append(
        label(
            18,
            360,
            "按首个配对编号取例，范围截止过门请求或终态。同一尺度，省略未观测地形。",
            "#405d71",
            12,
        )
    )
    return "".join(out) + "</svg>"


def charts(name):
    dest = LOG / "figures" / name
    dest.mkdir(parents=True, exist_ok=False)
    for label0, s in [
        ("gate", gate(name)),
        ("vertical", pair(name, "31")),
        ("lower", pair(name, "21")),
    ]:
        file = dest / (label0 + ".svg")
        file.write_text(s, encoding="utf8")
        from xml.etree.ElementTree import parse

        parse(file)
        print(file.name, file.stat().st_size)


if __name__ == "__main__":
    charts(sys.argv[1])
