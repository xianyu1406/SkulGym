from common52 import *
import numpy as np
from collections import Counter, defaultdict

NAMES = dict(
    near="固定近端",
    urgent="紧迫副目标",
    nearest_live="实时最近",
    all="全实体",
    masked="全实体网络遮挡对照",
)


def qtile(data, p):
    return round(float(np.percentile(data, p)), 2) if data else None


def summarize(rows):
    ok = [q for q in rows if q["valid"]]
    wins = [q["frames"] for q in ok if q["win"]]
    m = dict(
        n=len(rows),
        valid=len(ok),
        binding=sum(r["binding"] for r in rows),
        invalid=sum(r["status"] == "invalid" for r in rows),
        technical=sum(r["status"] == "technical" for r in rows),
        prefix_loss=sum(r["prefix"] for r in rows),
        recorded_loss=sum(r.get("loss", 0) for r in rows),
        worst=max([r["loss"] for r in ok], default=None),
        median=qtile(wins, 50),
        p95=qtile(wins, 95),
        aligned_p95=qtile([q["aligned"] for q in ok if q["win"]], 95),
    )
    for k in (
        "win clean loss early_loss hp_gain post1 post2 dealt total_dealt frames actions dash request active forced exchange cast miss multi three_alive two_wind three_wind "
        "two_cover three_cover sides four_before four_overlap four_plus external_cast external external_hit contact avoided third_loss unseen_goal outside_pair "
        "all_engaged all_cast all_contact all_hurt all_wind third_wind third_cast third_engaged third_contact third_hurt third_interrupted "
        "first_other wind_after1 wind_after2 strict strict_win strict_clean missing clear change_by_mask"
    ).split():
        m[k] = sum(r.get(k) or 0 for r in ok)
    for k in (
        "strict",
        "first_other",
        "all_cast",
        "four_plus",
        "external_hit",
        "third_engaged",
        "third_contact",
        "wind_after1",
        "wind_after2",
    ):
        m[k + "_clean"] = sum(r["clean"] for r in ok if r[k])
    for j in (1, 2):
        a = [r["follow" + str(j)] for r in ok if r["follow" + str(j)] is not None]
        m[f"reengage{j}_n"] = len(a)
        m[f"reengage{j}_p50"] = qtile(a, 50)
        m[f"reengage{j}_p95"] = qtile(a, 95)
        m[f"hurt_after{j}"] = sum(r["post" + str(j)] > 0 for r in ok)
    m["third_absent"] = len(ok) - m["third_engaged"]
    m["clean_valid"] = m["clean"] / len(ok) if ok else None
    m["clean_assigned"] = m["clean"] / len(rows)
    m["win_assigned"] = m["win"] / len(rows)
    m["wind_3way"] = sum(bool(r["three_wind"]) for r in ok)
    m["wind_2way"] = sum(bool(r["two_wind"]) for r in ok)
    m["four_without_coverage"] = sum(bool(r["four_plus"] and not r["strict"]) for r in ok)
    m["isolated_strict"] = sum(
        bool(
            r["strict"] and not r["four_plus"] and not r["external_hit"] and not r["external_cast"]
        )
        for r in ok
    )
    m["strict_no_four"] = sum(bool(r["strict"] and not r["four_plus"]) for r in ok)
    m["multi_coverage"] = sum(bool(r["two_cover"]) for r in ok)
    return m


def groups(rows, keys):
    packages = defaultdict(list)
    for q in rows:
        packages[tuple(q[k] for k in keys)].append(q)
    return [(dict(zip(keys, index)), v) for index, v in sorted(packages.items())]


def pairs(out, rows):
    exam = [v for v in rows if v["phase"] == "exam"]
    exports = []
    counts = []
    for a, b in [
        ("near", "nearest_live"),
        ("near", "urgent"),
        ("all", "near"),
        ("all", "masked"),
        ("all", "nearest_live"),
    ]:
        for tag, part in groups(exam, ["domain"]):
            ix = {(q["name"], q["rep"], q["arm"]): q for q in part}
            samples = []
            for q in part:
                if q["arm"] != a:
                    continue
                peer = ix.get((q["name"], q["rep"], b))
                if not peer:
                    continue
                valid = bool(q["valid"] and peer["valid"])
                z = tag | dict(
                    a=a,
                    b=b,
                    name=q["name"],
                    rep=q["rep"],
                    group=q["stratum"],
                    a_id=q["id"],
                    b_id=peer["id"],
                    valid=valid,
                    assigned=q["clean"] - peer["clean"],
                    win=q["win"] - peer["win"],
                )
                for k in [
                    "clean",
                    "loss",
                    "frames",
                    "miss",
                    "request",
                    "dash",
                    "post1",
                    "post2",
                    "strict",
                ]:
                    z[k] = (
                        None
                        if not valid or (k == "frames" and not (q["win"] and peer["win"]))
                        else (q[k] - peer[k]) * (1 if k in ("clean", "strict") else -1)
                    )
                for k in (
                    "start_x",
                    "start_dx",
                    "start_phase",
                    "start_faces",
                    "start_cd",
                    "start_hp",
                    "first_hurt",
                    "loss",
                ):
                    z["a_" + k] = q.get(k)
                    z["b_" + k] = peer.get(k)
                samples.append(z)
                exports.append(z)
            for cohort in ["all", "continuous", "pressure"]:
                for metric in [
                    "win",
                    "assigned",
                    "clean",
                    "loss",
                    "frames",
                    "miss",
                    "request",
                    "post1",
                    "post2",
                ]:
                    x = [
                        k
                        for k in samples
                        if (cohort == "all" or k["group"] == cohort) and k[metric] is not None
                    ]
                    for unit, v in (
                        ("rep", [s[metric] for s in x]),
                        ("case", [sum(t[metric] for t in p) for _, p in groups(x, ["name"])]),
                    ):
                        counts.append(
                            tag
                            | dict(
                                a=a,
                                b=b,
                                stratum=cohort,
                                metric=metric,
                                unit=unit,
                                n=len(v),
                                better=sum(d > 0 for d in v),
                                same=sum(d == 0 for d in v),
                                worse=sum(d < 0 for d in v),
                                sum_advantage=sum(v),
                            )
                        )
    csvout(out / "paired.csv", exports)
    csvout(out / "paired-summary.csv", counts)


def tabulate(out, rows, diagnostics):
    csvout(out / "episodes.csv", rows)
    csvout(out / "failures.csv", [r for r in rows if not r["clean"]])
    threats = [
        dict(
            phase=r["phase"], id=r["id"], arm=r["arm"], name=r["name"], domain=r["domain"], **event
        )
        for r in rows
        for event in r.get("sources", [])
    ]
    csvout(out / "loss-events.csv", threats)
    for name, extra in [
        ("total", []),
        ("strata", ["stratum"]),
        ("by-case", ["name"]),
        ("by-family", ["group"]),
        ("by-room", ["seed"]),
    ]:
        table = [
            k | summarize(v) for k, v in groups(rows, ["phase", "domain", "lead", "arm"] + extra)
        ]
        csvout(out / (name + ".csv"), table)
    csvout(out / "calibration-detail.csv", diagnostics)
    combined = []
    for k, group in groups(diagnostics, ["phase", "seed", "condition", "limit"]):
        q = {
            j: sum(x[j] for x in group)
            for j in (
                "n",
                "player_abs",
                "objects",
                "dx_abs",
                "phase_error",
                "direction_error",
                "matched",
                "lost",
                "extra",
            )
        }
        combined.append(
            k
            | q
            | dict(
                player_mae=round(q["player_abs"] / max(1, q["n"]), 6),
                dx_mae=round(q["dx_abs"] / max(1, q["objects"]), 6),
                wind_error=round(q["phase_error"] / max(1, q["objects"]), 6),
                face_error=round(q["direction_error"] / max(1, q["objects"]), 6),
            )
        )
    csvout(out / "calibration.csv", combined)
    pairs(out, rows)
    summary = [
        "# V5.2 分配与暴露明细",
        "",
        "[原始记录](raw-index.csv) · [全部分配](episodes.csv) · [按起点](by-case.csv) · [准备类型](by-family.csv) · [判定事件](loss-events.csv) · [配对](paired-summary.csv) · [失败](failures.csv)",
        "",
        "全分配包括准备无效与技术失败。有效损失包含非目标造成的伤害。首杀后损失包含二杀后损失。时间只统计成功回合。三个目标都出现过前摇、同时前摇、同时有方向覆盖、都实际接触是不同指标。",
        "",
    ]
    for phase in ("exam", "timing"):
        chosen = [r for r in rows if r["phase"] == phase]
        for label in ["all", "continuous", "pressure"] if phase == "exam" else ["all"]:
            summary.extend(
                [
                    "## "
                    + ("主验收" if phase == "exam" else "提前接管")
                    + " · "
                    + {"all": "合计", "pressure": "压力", "continuous": "连续"}[label],
                    "",
                    "| 控制器 | 提前 | 三杀 / 分配 | 无伤 / 有效 | 损失 / 最坏 | 首杀后 / 二杀后损失 | 中位 / P95 帧 | 空挥 / 判定 | 冲刺请求 / 启动 | 三方前摇重叠 | 三方覆盖 | 覆盖时无伤三杀 | 第三人未出手或未前摇 | 额外承伤 |",
                    "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
                ]
            )
            for k, v in groups(
                [q for q in chosen if label == "all" or q["stratum"] == label],
                ["domain", "arm", "lead"],
            ):
                s = summarize(v)
                name = ("真机 " if k["domain"] == "live" else "模拟 ") + NAMES[k["arm"]]
                summary.append(
                    "| "
                    + " | ".join(
                        map(
                            str,
                            [
                                name,
                                k["lead"],
                                f"{s['win']}/{s['n']}",
                                f"{s['clean']}/{s['valid']}",
                                f"{s['loss']}/{s['worst']}",
                                f"{s['post1']}/{s['post2']}",
                                f"{s['median']}/{s['p95']}",
                                f"{s['miss']}/{s['cast']}",
                                f"{s['request']}/{s['dash']}",
                                s["wind_3way"],
                                s["strict"],
                                s["strict_clean"],
                                s["third_absent"],
                                s["external"],
                            ],
                        )
                    )
                    + " |"
                )
            summary.append("")
    (out / "RESULTS.md").write_text("\n".join(summary), encoding="utf8", newline="\n")
