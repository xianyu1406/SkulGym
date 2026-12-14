"""Assigned, eligible and paired estimands. Repetitions are nested inside a physical program."""

from common53 import *
from capture_audit53 import raw
from score53 import needs_more

NAMES = {
    "all": "冻结 all",
    "urgent": "冻结 urgent",
    "rule": "urgent + 规则",
    "neural": "all + 弹体网络",
    "masked": "同权重遮挡",
    "all_rule": "all + 规则",
}
FIELDS = "win clean binding keeper melee_loss target extra other unknown post1 post2 loss loss0 loss1 loss2 keeper0 keeper1 keeper2 target0 target1 target2 extra0 extra1 extra2 threat threat_after1 threat_after2 alarmed hit dodged key_edits accepted dash_changes request dash miss cast dealt total_dealt three_cover strict strict_clean overlap_loss unavailable_loss mixed cooldown ended_flying swap_threat warned_changes orb_contacts no_contact orb_decisions opportunities triggers actions early_loss first_other flight_at_switch wind_after1 wind_after2 clear".split()


def pct(v, n=50):
    return round(float(np.percentile(v, n)), 3) if v else None


def aggregate(v):
    ok = [x for x in v if x["valid"]]
    wins = [x["frames"] for x in ok if x["win"]]
    stats = {k: sum(q.get(k) or 0 for q in ok) for k in FIELDS}
    earned = sum(q["loss"] for q in v)
    return dict(
        n=len(v),
        valid=len(ok),
        invalid=len(v) - len(ok),
        **stats,
        assigned_loss=earned,
        prefix_loss=sum(t.get("prefix") or 0 for t in v),
        worst=max([x["loss"] for x in ok], default=None),
        median=pct(wins),
        p95=pct(wins, 95),
        aligned=pct([x["aligned"] for x in ok if x["win"]], 95),
        first_hit=pct([x["first_hurt"] for x in ok if x.get("first_hurt")]),
        first_keeper=pct([x["first_keeper"] for x in ok if x.get("first_keeper")]),
        after1=pct([x["follow1"] for x in ok if x.get("follow1")]),
        after2=pct([x["follow2"] for x in ok if x.get("follow2")]),
        hit_episodes=sum(bool(x["hit"]) for x in ok),
        miss_rate=stats["miss"] / max(1, stats["cast"]),
        per100_keeper=round(100 * stats["keeper"] / stats["threat"], 2)
        if stats["threat"]
        else None,
        per100=round(100 * stats["loss"] / stats["opportunities"], 2)
        if stats["opportunities"]
        else None,
        win_assigned=stats["win"] / len(v),
        clean_assigned=stats["clean"] / len(v),
        clean_eligible=stats["clean"] / len(ok) if ok else None,
        mixed_episodes=sum(x["any_mixed"] for x in ok),
        overflow=sum(x["tracker"].get("overflow", 0) for x in ok),
        peak=max([x["tracker"].get("peak", 0) for x in ok], default=0),
        invalid_coord=sum(x["tracker"].get("invalid", 0) for x in ok),
        unknown_velocity=sum(x["tracker"].get("unknown_velocity", 0) for x in ok),
        unknown_box=sum(x["tracker"].get("unknown_box", 0) for x in ok),
        untracked_owner=sum(x["tracker"].get("owner_missing", 0) for x in ok),
        reappeared=sum(x["tracker"].get("reappeared", 0) for x in ok),
        disappeared=sum(x["tracker"].get("disappeared", 0) for x in ok),
    )


def comparisons(rows, out):
    details = []
    summary = []
    for phase, sub in group([x for x in rows if x["phase"] in ("exam", "supplement")], "phase"):
        index = {(r["name"], r["rep"], r["arm"]): r for r in sub}
        for a, b in [
            ("rule", "urgent"),
            ("neural", "all"),
            ("neural", "urgent"),
            ("neural", "masked"),
            ("neural", "rule"),
            ("all", "masked"),
            ("all", "urgent"),
        ]:
            label = phase | dict(a=a, b=b)
            comparisons = []
            for x in sub:
                if x["arm"] != a:
                    continue
                y = index.get((x["name"], x["rep"], b))
                if y is None:
                    continue
                ok = bool(x["valid"] and y["valid"])
                row = label | dict(
                    name=x["name"],
                    rep=x["rep"],
                    seed=x["seed"],
                    group=x["group"],
                    a_id=x["id"],
                    b_id=y["id"],
                    valid=ok,
                    win=x["win"] - y["win"],
                    assigned=x["clean"] - y["clean"],
                )
                for tag in [
                    "start_dx",
                    "start_phase",
                    "start_faces",
                    "start_cd",
                    "start_x",
                    "loss",
                    "keeper",
                    "first_hurt",
                    "threat",
                    "mixed",
                    "early_loss",
                ]:
                    row["a_" + tag] = x.get(tag)
                    row["b_" + tag] = y.get(tag)
                for tag in [
                    "clean",
                    "loss",
                    "keeper",
                    "melee_loss",
                    "frames",
                    "post1",
                    "post2",
                    "miss",
                    "dash",
                    "overlap_loss",
                ]:
                    row[tag] = (
                        (x[tag] - y[tag]) * (1 if tag == "clean" else -1)
                        if ok and (tag != "frames" or (x["win"] and y["win"]))
                        else None
                    )
                details.append(row)
                comparisons.append(row)
            for z in (0, 17, 694):
                for metric in [
                    "win",
                    "assigned",
                    "clean",
                    "loss",
                    "keeper",
                    "melee_loss",
                    "post1",
                    "post2",
                    "frames",
                    "miss",
                    "dash",
                    "overlap_loss",
                ]:
                    v = [
                        x
                        for x in comparisons
                        if x[metric] is not None and (not z or z == x["seed"])
                    ]
                    if not v:
                        continue
                    for unit, t in [
                        ("rep", [x[metric] for x in v]),
                        ("prefix", [sum(x[metric] for x in u) for _, u in group(v, "name")]),
                    ]:
                        pos = sum(x > 0 for x in t)
                        neg = sum(x < 0 for x in t)
                        p = (
                            1.0
                            if pos + neg == 0
                            else min(
                                1.0,
                                2
                                * sum(math.comb(pos + neg, j) for j in range(min(pos, neg) + 1))
                                / 2 ** (pos + neg),
                            )
                        )
                        summary.append(
                            label
                            | dict(
                                seed=z,
                                metric=metric,
                                unit=unit,
                                n=len(t),
                                better=pos,
                                tie=len(t) - pos - neg,
                                worse=neg,
                                advantage=sum(t),
                                sign_test_two_sided=p,
                            )
                        )
    csvout(out / "paired.csv", details)
    csvout(out / "comparisons.csv", summary)


def secondary(out, rows, hits, shots, alerts, actions, post):
    agg = []
    for tag, v in group(shots, "phase", "seed", "arm"):
        for method in ("recorded", "predicted"):
            paired = [(x[method], x["contact"]) for x in v]
            matched = [p - h for p, h in paired if p != None and h != None and abs(p - h) <= 2]
            pred = sum(p is not None for p, h in paired)
            cnt = sum(h is not None for p, h in paired)
            agg.append(
                tag
                | dict(
                    method=method,
                    tracks=len(v),
                    contact=cnt,
                    match=len(matched),
                    extra=pred - len(matched),
                    miss=cnt - len(matched),
                    mae=pct(list(map(abs, matched))),
                    max_travel_error=max(q["max_err"] for q in v),
                    unknown_box=sum(t["unknown_box"] for t in v),
                    censored=sum(t["inflight"] for t in v),
                )
            )
    csvout(out / "ballistics.csv", agg)
    scores = []
    for keys in [("phase",), ("phase", "arm")]:
        for tag, v in group(alerts, *keys):
            for policy in ("static", "trend", "left", "right"):
                a = [q for q in v if q[policy]]
                scores.append(
                    dict(arm="total")
                    | tag
                    | dict(
                        predictor=policy,
                        n=len(v),
                        alerts=len(a),
                        matched=sum(q["label"] == "contact" for q in a),
                        lost=sum(q["label"] == "contact" and not q[policy] for q in v),
                        negative=sum(q["label"] == "negative" for q in a),
                        censored=sum(q["label"] == "censored" for q in a),
                        instances=len({(r["id"], r["src"], r["shot"], r["generation"]) for r in a}),
                        choice_safe=sum(
                            bool(q["static"] and (not q["left"] or not q["right"])) for q in v
                        ),
                    )
                )
    csvout(out / "forecast.csv", scores)
    responses = []
    for k, v in group(actions, "phase", "seed", "arm"):
        edits = [x for x in v if x["changed"]]
        responses.append(
            k
            | dict(
                decisions=len(v),
                alarm=sum(bool(x["eta"]) for x in v),
                edits=len(edits),
                new_dash=sum(6 <= x["code"] <= 8 for x in edits),
                activated=sum(6 <= x["code"] <= 8 and x["dash"] for x in edits),
                denied=sum(6 <= x["code"] <= 8 and not x["dash"] for x in edits),
                withheld=sum(6 <= x["base"] <= 8 and x["code"] not in (6, 7, 8) for x in edits),
                walks=sum(x["code"] in (1, 2) for x in edits),
                walk_progress=sum(bool(x["accepted"]) and x["code"] in (1, 2) for x in edits),
                wait=sum(x["code"] == 0 for x in edits),
                near_melee=sum(x["melee"] for x in edits),
                immediate_loss=sum(x["loss"] for x in edits),
            )
        )
    csvout(out / "responses.csv", responses)
    sources = []
    for k, g in group(hits, "phase", "seed", "arm", "cause", "stage"):
        sources.append(
            k
            | dict(
                contacts=len(g),
                damaging=sum(x["amount"] > 0 for x in g),
                loss=sum(x["amount"] for x in g),
                dodge=sum(x["evading"] and not x["amount"] for x in g),
                first=min(x["tick"] for x in g),
            )
        )
    csvout(out / "sources-summary.csv", sources)
    merged = []
    for tag, g in group(post, "id"):
        t = next(q for q in rows if q["phase"] == "follow" and q["id"] == tag["id"])
        merged.append(
            tag
            | dict(
                name=t["name"],
                seed=t["seed"],
                arm=t["arm"],
                end=t["frames"],
                at_triple=t["remaining"],
                clear_at_triple=t["clear"],
                after_ticks=len(g),
                remaining=g[-1]["remaining"],
                wave=g[-1]["wave"],
                exit=g[-1]["exit"],
                clear_any=sum(int(x["clear"]) for x in g),
                additional_taken=g[-1]["taken"] - t["loss"],
                casts=sum(x["attack"] for x in g),
            )
        )
    csvout(out / "continuation.csv", merged)
    clock = []
    for tag, g in group([r for r in rows if r["phase"] == "timing"], "name", "rep"):
        orig = next((r for r in g if not r["lead"]), None)
        if orig:
            for x in g:
                if x["lead"]:
                    clock.append(
                        tag
                        | dict(
                            lead=x["lead"],
                            earlier=x["id"],
                            original=orig["id"],
                            earned=orig["loss"] - x["loss"],
                            lead_loss=x["early_loss"],
                            earlier_loss=x["loss"],
                            base_loss=orig["loss"],
                        )
                    )
    csvout(out / "time-pairs.csv", clock)


def report(out, phases, limit=None):
    data = raw(out, phases, limit)
    rows = data[0]
    for name, keys in [
        ("total", ()),
        ("room", ("seed",)),
        ("groups", ("group",)),
        ("by-program", ("name",)),
    ]:
        stats = [k | aggregate(v) for k, v in group(rows, "phase", "arm", "lead", *keys)]
        csvout(out / (name + ".csv"), stats)
    csvout(out / "failures.csv", [r for r in rows if not r["clean"]])
    comparisons(rows, out)
    secondary(out, *data)
    text = [
        "# V5.3 真机验收表",
        "",
        "[原始文件](raw-index.csv) · [逐起点](by-program.csv) · [威胁与损失](episodes.csv) · [每次接触](sources.csv) · [逐弹体](shots.csv) · [告警窗](windows.csv) · [按键](actions.csv) · [配对](comparisons.csv) · [失败](failures.csv)",
        "",
        "按威胁弹体去重，满足静止外推 12 帧放宽 0.30 的警报，或有确认接触，即计入该分母。近战接触与弹体威胁分别统计。不同策略可改变暴露量。无机会时不报告百分比。",
        "",
    ]
    for phase in phases:
        for seed in (0, 17, 694) if phase == "exam" else (0,):
            sub = [q for q in rows if q["phase"] == phase and (not seed or q["seed"] == seed)]
            text += [
                "## " + phase + " · " + {0: "合计", 17: "06 房", 694: "24 房"}[seed],
                "",
                "| 策略 | 提前 | 三杀 / 分配 | 无伤 / 有效 | Keeper / 近战 | 总损失 / 最坏 | 弹体威胁 / 扣血 | 百威胁 HP | 首杀后 / 二杀后 | 中位 / P95 | 空挥 / 判定 | 冲刺请求 / 起手 |",
                "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
            ]
            for k, v in group(sub, "arm", "lead"):
                a = aggregate(v)
                cells = [
                    NAMES[k["arm"]],
                    k["lead"],
                    f"{a['win']}/{a['n']}",
                    f"{a['clean']}/{a['valid']}",
                    f"{a['keeper']}/{a['melee_loss']}",
                    f"{a['loss']}/{a['worst']}",
                    f"{a['threat']}/{a['hit']}",
                    a["per100_keeper"] if a["threat"] else "缺样",
                    f"{a['post1']}/{a['post2']}",
                    f"{a['median']}/{a['p95']}",
                    f"{a['miss']}/{a['cast']}",
                    f"{a['request']}/{a['dash']}",
                ]
                text.append("| " + " | ".join(map(str, cells)) + " |")
            text.append("")
    (out / "RESULTS.md").write_text("\n".join(text), encoding="utf8", newline="\n")


if __name__ == "__main__":
    selected = ["development", "exam", "timing", "follow"]
    if needs_more()["supplement"]:
        selected.append("supplement")
    report(OUT / "results", selected)
