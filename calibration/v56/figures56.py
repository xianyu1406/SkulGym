"""Render chart source only from recorded measurements. The plotted paths are telemetry."""

from common56 import *
from plot52 import Figure

M = "#526778"
G = "#007665"
B = "#2c64aa"
A = "#b74b25"
K = "#172e46"
LIGHT = "#e5edf1"


def head(title, caption, tag, height):
    f = Figure(1250, height)
    f.label(43, 42, "SKULGYM    /    5.6          " + tag, 16, G, 700)
    f.label(43, 91, title, 32, K, 700)
    f.label(43, 132, caption, 17, M)
    return f


def forecast():
    curves = {q["method"]: q for q in csvread(OUT / "history/forecast.csv")}
    f = head(
        "只记高度，还是同时核对脚下支撑面？",
        "95 局历史记录，236 次同源重复扣血。按决策与来源统计预警，按事件去重计算覆盖。",
        "HISTORICAL REPLAY",
        678,
    )
    f.box(36, 158, 1178, 439, "white", 14)
    for x, title in [
        (63, "预测条件"),
        (340, "提前 9 至 20 帧覆盖的事件数"),
        (787, "每千窗无随后命中的报警数"),
    ]:
        f.label(x, 202, title, 18, K, 700)
    for j, kind in enumerate(
        ("point", "point_surface", "span", "span_surface", "height_only", "height_only_surface")
    ):
        row = curves[kind]
        text = [
            "受伤点",
            "受伤点 + 支撑面",
            "同源点之间的范围",
            "范围 + 支撑面",
            "受伤高度",
            "高度 + 支撑面",
        ][j]
        color = G if j % 2 else B
        y = 256 + j * 59
        f.label(63, y, text, 18, K)
        f.box(340, y - 16, 298, 16, LIGHT, 4)
        f.box(340, y - 16, 298 * int(float(row["warned_hits"])) / 236, 16, color, 4)
        f.label(653, y, str(int(float(row["warned_hits"]))) + " / 236", 17, color, 700)
        f.box(788, y - 16, 304, 16, LIGHT, 4)
        f.box(788, y - 16, 304 * float(row["per1000"]) / 30, 16, color if j != 4 else A, 4)
        f.label(1115, y, str(round(float(row["per1000"]), 2)), 17, color if j != 4 else A, 700)
        if j in (1, 3):
            f.box(63, y + 22, 1100, 1, LIGHT)
    f.label(
        44,
        641,
        "右列只计未来 20 帧完整可见且没有同源扣血的提示。历史预警未改变操作，不能据此计算减伤量。",
        17,
        M,
    )
    f.save(OUT / "charts/warnings.svg")


def route():
    pairs = []
    for a in ("A", "B"):
        t = next(q for q in trials("testseen") if q["arm"] == a and q["map"] == "21(Clone)")
        history = []
        for v in stream(OUT / "testseen" / t["file"]):
            if v["kind"] == "decision" and v["task"] == "exit" and v["code"] == 98:
                break
            if v["kind"] in ("spawn", "frame"):
                s = v["state"]
                history.append((s["footX"], s["footY"], s["grounded"], v.get("loss", 0)))
        pairs.append((t, history))
    assert pairs[0][0]["seed"] == pairs[1][0]["seed"]
    f = head(
        "相同起点，能否找到另一侧的下降口？",
        "21 房独立新种子。曲线为真实足底轨迹，横轴与纵轴采用相同世界尺度。只画到首次尝试过门或预算耗尽。",
        "MATCHED TRAJECTORIES",
        748,
    )
    pts = [v for _, r in pairs for v in r]
    x0 = min(q[0] for q in pts)
    x1 = max(q[0] for q in pts)
    y0 = min(q[1] for q in pts)
    y1 = max(q[1] for q in pts)
    scale = min(460 / (x1 - x0), 362 / (y1 - y0))
    for j, (t, r) in enumerate(pairs):
        left = 35 + j * 600
        color = G if j else B
        f.box(left, 161, 580, 505, "white", 15)
        f.label(
            left + 20,
            207,
            ("A   原路线" if not j else "B   多段路线") + "     #" + str(t["id"]).zfill(3),
            21,
            color,
            700,
        )
        f.label(
            left + 316,
            207,
            ("已过门" if t["passed"] else "超时") + "    实扣 " + str(round(t["loss"])) + " HP",
            17,
            K,
            700,
        )
        X = lambda x: left + 290 + (x - (x0 + x1) / 2) * scale
        Y = lambda y: 420 - (y - (y1 + y0) / 2) * scale
        for y in range(math.ceil(y0), math.floor(y1) + 1):
            if y % 4 == 0:
                f.box(left + 56, Y(y), 500, 1, LIGHT)
                f.label(left + 16, Y(y) + 4, y, 13, M)
        for x in range(math.ceil(x0), math.floor(x1) + 1):
            if x % 5 == 0:
                f.box(X(x), 238, 1, 364, LIGHT)
                f.label(X(x) - 7, 634, x, 13, M)
        track = []
        for x, y, on, loss in r:
            if on:
                f.box(X(x) - 2, Y(y) + 4, 4, 2, "#91a3ae")
            p = f"{X(x):.1f},{Y(y):.1f}"
            if not track or track[-1] != p:
                track.append(p)
        f.s.append(
            f'<polyline points="{" ".join(track)}" fill="none" stroke="{color}" stroke-width="2.4" opacity=".8"/>'
        )
        for x, y, on, loss in r:
            if loss:
                f.s.append(f'<circle cx="{X(x)}" cy="{Y(y)}" r="4.5" fill="{A}" stroke="white"/>')
        for idx, label in ((0, "起点"), (-1, "结束")):
            x = X(r[idx][0])
            y = Y(r[idx][1])
            f.box(x - 5, y - 5, 10, 10, K, 2)
            f.label(x + 7, y - 10, label, 14, K, 700)
    f.label(
        44,
        710,
        "横线表示走过的地面，橙点表示实际扣血。B 通过了这个房间，但承伤高于 A，单例不能代替全组对照。",
        17,
        M,
    )
    f.save(OUT / "charts/paths.svg")


def outcomes():
    d = {(r["phase"], r["arm"]): r for r in csvread(OUT / "results/overall.csv")}
    f = head(
        "完成率和代价需要一起比较",
        "A 为冻结基线，B 只改变多段导航，C 只增加风险干预。两房任务从首房计分，需确认连续两次换房。",
        "FROZEN EVALUATION",
        814,
    )
    f.box(36, 158, 1178, 570, "white", 14)
    for x, v in [
        (62, "验证批次"),
        (256, "A   完成 / 分配"),
        (516, "候选   完成 / 分配"),
        (794, "死亡   A / 候选"),
        (994, "实扣 HP / 局"),
    ]:
        f.label(x, 206, v, 17, K, 700)
    for i, (name, title) in enumerate(
        [
            ("regress", "原起点回归"),
            ("testseen", "已见房新种子"),
            ("safety", "纯风险干预"),
            ("blind", "留出房型"),
            ("chain", "已见房两房"),
            ("novelchain", "留出房两房"),
        ]
    ):
        y = 264 + 83 * i
        arms = ["A", "C" if name == "safety" else "B"]
        rows = [d[name, c] for c in arms]
        f.label(62, y, title, 18, K, 700)
        for j, r in enumerate(rows):
            n = int(r["n"])
            wins = int(float(r["success"]))
            color = G if j else B
            x = 256 + 260 * j
            f.box(x, y - 15, 137, 16, LIGHT, 3)
            f.box(x, y - 15, 137 * wins / n, 16, color, 3)
            f.label(x + 151, y, arms[j] + " " + str(wins) + "/" + str(n), 17, color, 700)
        f.label(820, y, "  /  ".join(str(int(float(q["death"]))) for q in rows), 18, A)
        f.label(989, y, "  /  ".join("%.1f" % float(q["mean_loss"]) for q in rows), 17, K)
        if i < 5:
            f.box(61, y + 36, 1100, 1, LIGHT)
    f.label(
        45,
        775,
        "右侧总是先列 A。失败和死亡全部保留。绕行后接触更多敌人时，累计扣血可能上升。",
        17,
        M,
    )
    f.save(OUT / "charts/outcomes.svg")


if __name__ == "__main__":
    (OUT / "charts").mkdir(exist_ok=True)
    forecast()
    route()
    outcomes()
