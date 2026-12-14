"""Outcome tables with paired physical openings, assigned denominators and stage symmetry."""

from collections import Counter
import numpy as np
from shared5 import OUT, read, write, rows, csvout
from audit5 import audit, gaps

NAMES = {"frozen": "V4.1 冻结", "candidate": "V5 候选", "guard": "主动防御规则"}
SPLITS = {"first": "首轮新起点", "final": "候选独立盲测", "legacy": "原接管时机回归"}


def describe(t, record, domain):
    summary = t["summary"]
    a = record.get("initial")
    d = {k: v for k, v in t.items() if k not in ("summary", "frames", "decisions", "initial")}
    d.update(summary)
    d["domain"] = domain
    if a:
        d.update(
            start_hp=a["hp"],
            cd=round(a["cd"] * 42),
            chain=a["window"],
            uses=a["uses"],
            face=a["face"],
            x0=a["x"],
            start_enemy_count=a.get("world", {}).get("enemy_count"),
            map=a.get("world", {}).get("map", "05(Clone)"),
            role=("near" if t["slot"] == t["near"] else "far"),
            opening_wind=sum(z["wind"] for z in a["actors"]),
        )
        for i, b in enumerate(a["actors"]):
            for field in ("id", "x", "hp", "dir", "phase", "wind", "seq"):
                d[f"slot{i}_{field}"] = b[field]
    return d


def percentile(q, key, p=50):
    values = [t[key] for t in q if t.get(key) != None]
    return round(float(np.percentile(values, p)), 3) if values else None


def stats(q):
    n = len(q)
    dual = [r for r in q if r["kill"]]
    switches = [r for r in q if r["switched"]]
    result = dict(
        n=n,
        starts=len({t["name"] for t in q}),
        **{
            k: sum(t[k] for t in q)
            for k in (
                "kill",
                "clean",
                "by360",
                "world360",
                "loss",
                "early_loss",
                "post_loss",
                "after_switch",
                "external",
                "post_external",
                "miss",
                "casts",
                "attack_A",
                "attack_B",
                "attack_requests",
                "attack_starts",
                "dash_requests",
                "dash_starts",
                "technical",
                "switched",
                "interior_switch",
                "exchange",
                "double_cast",
                "missing_frames",
            )
        },
    )
    result.update(
        same_tick=sum(t["route"] == "same_tick" for t in q),
        other_first=sum(t["route"] == "other_first" for t in q),
        timeout=sum(t["status"] == "timeout" for t in q),
        player_dead=sum(not t["alive"] for t in q),
        post_hurt=sum(t["post_loss"] > 0 for t in q),
        after_switch_hurt=sum(t["post_loss"] > 0 for t in switches),
        follow=sum(t["hit_delay"] is not None for t in switches),
        switch_win=sum(t["kill"] for t in switches),
        switch_clean=sum(t["clean"] for t in switches),
        switch_wind=sum(t["survivor_wind"] for t in switches),
        hit_median=percentile(switches, "hit_delay"),
        hit_p95=percentile(switches, "hit_delay", 95),
        switch_hp=percentile(switches, "switch_remain"),
        finish_median=percentile(switches, "finish_delay"),
        finish_p95=percentile(switches, "finish_delay", 95),
        median=percentile(dual, "second"),
        p95=percentile(dual, "second", 95),
        world_median=percentile(dual, "aligned_end"),
        world_p95=percentile(dual, "aligned_end", 95),
        wave_empty=sum(t["wave_empty"] is True for t in q),
        exit_available=sum(t["exit_available"] is True for t in q),
        room_count=sum(t["room_confirmed"] is True for t in q),
        remaining=percentile(q, "remaining"),
    )
    for key, den in (
        ("kill", n),
        ("clean", n),
        ("miss", result["casts"]),
        ("switched", n),
        ("switch_win", len(switches)),
        ("loss", n),
    ):
        result[key + "_rate"] = result[key] / den if den else None
    return result


def compare(left, right, arms, label, domain):
    answer = []

    def index(t):
        return t["name"], t["rep"], t["binding"]

    y = {index(t): t for t in right}
    assert len(y) == len(right) == len(left)
    pairs = [(t, y[index(t)]) for t in left]
    for field in (
        "kill",
        "clean",
        "loss",
        "post_loss",
        "frames",
        "aligned_end",
        "miss",
        "dash_requests",
    ):
        diffs = [
            (a["name"], (a[field] - b[field]) * (1 if field in ("kill", "clean") else -1))
            for a, b in pairs
            if field not in ("frames", "aligned_end") or (a["kill"] and b["kill"])
        ]
        for unit in ("trial", "opening"):
            scores = (
                [v for _, v in diffs]
                if unit == "trial"
                else [
                    sum(v for k, v in diffs if k == name)
                    for name in sorted({key for key, _ in diffs})
                ]
            )
            answer.append(
                dict(
                    domain=domain,
                    split=label,
                    arms=arms,
                    metric=field,
                    unit=unit,
                    n=len(scores),
                    win=sum(v > 0 for v in scores),
                    tie=sum(v == 0 for v in scores),
                    loss=sum(v < 0 for v in scores),
                )
            )
    return answer


def tabulate(folder, data):
    all_trials = []
    summaries = []
    by = []
    pairs = []
    paired_cold = []
    gaps_out = []
    catalog = {}
    for domain, stage, records in data:
        all_trials.extend(records)
        for split in sorted({r["split"] for r in records}):
            q = [r for r in records if r["split"] == split]
            grouped = {}
            for policy, lead in sorted({(r["policy"], r["lead"]) for r in q}):
                cohort = [t for t in q if t["policy"] == policy and t["lead"] == lead]
                label = ("early" if lead else "normal") if split == "legacy" else policy
                grouped[label] = cohort
                axes = (
                    ["all"]
                    + sorted({t["group"] for t in cohort})
                    + sorted({t["binding"] for t in cohort})
                )
                if split == "legacy":
                    axes += ["cold8", "b004", "b017"]
                for axis in axes:
                    rows_ = [
                        t
                        for t in cohort
                        if axis in ("all", t["group"], t["binding"])
                        or axis == "cold8"
                        and t["name"].startswith("new-cold")
                        or axis in ("b004", "b017")
                        and t["name"].startswith(axis)
                    ]
                    m = stats(rows_)
                    catalog["/".join((domain, split, label, axis))] = m
                    summaries.append(dict(domain=domain, split=split, arm=label, axis=axis, **m))
                for name in sorted({t["name"] for t in cohort}):
                    for binding in sorted({t["binding"] for t in cohort} | {"all"}):
                        block = [
                            t
                            for t in cohort
                            if t["name"] == name and binding in ("all", t["binding"])
                        ]
                        by.append(
                            dict(
                                domain=domain,
                                split=split,
                                arm=label,
                                name=name,
                                binding=binding,
                                **stats(block),
                            )
                        )
            if split == "legacy":
                normals = {(t["name"], t["rep"], t["binding"]): t for t in grouped["normal"]}
                for r in grouped["early"]:
                    b = normals[r["name"], r["rep"], r["binding"]]
                    assert b.get("slot") == r.get("slot") and b["limit"] + 16 == r["limit"]
                    paired_cold.append(
                        dict(
                            domain=domain,
                            name=b["name"],
                            rep=b["rep"],
                            slot=b.get("slot"),
                            **{
                                arm + "_" + k: v[k]
                                for arm, v in (("normal", b), ("early", r))
                                for k in (
                                    "id",
                                    "role",
                                    "cd",
                                    "loss",
                                    "post_loss",
                                    "early_loss",
                                    "kill",
                                    "clean",
                                    "frames",
                                    "aligned_end",
                                    "world360",
                                    "route",
                                )
                            },
                        )
                    )
                for group in ("legacy", "cold8"):
                    left, right = (
                        [
                            t
                            for t in grouped[k]
                            if group == "legacy" or t["name"].startswith("new-cold")
                        ]
                        for k in ("early", "normal")
                    )
                    pairs.extend(compare(left, right, "early-normal", group, domain))
            else:
                for k, b in (("frozen", "guard"), ("candidate", "guard"), ("candidate", "frozen")):
                    if k in grouped:
                        pairs.extend(compare(grouped[k], grouped[b], k + "-" + b, split, domain))
    for key, s in catalog.items():
        if not key.startswith("live/"):
            continue
        b = catalog["sim/" + key[5:]]
        for metric in (
            "kill_rate",
            "clean_rate",
            "loss_rate",
            "miss_rate",
            "switched_rate",
            "switch_win_rate",
            "hit_median",
            "finish_median",
            "median",
            "p95",
            "dash_requests",
            "dash_starts",
        ):
            den = (
                "casts"
                if metric == "miss_rate"
                else "switched"
                if metric in ("switch_win_rate", "hit_median", "finish_median")
                else "n"
            )
            gaps_out.append(
                dict(
                    split=key.split("/")[1],
                    arm=key.split("/")[2],
                    axis=key.split("/")[3],
                    metric=metric,
                    live=s[metric],
                    live_den=s[den],
                    sim=b[metric],
                    sim_den=b[den],
                    gap=s[metric] - b[metric] if None not in (s[metric], b[metric]) else None,
                )
            )
    csvout(folder / "episodes.csv", all_trials)
    csvout(folder / "switches.csv", [t for t in all_trials if t["switched"]])
    csvout(folder / "groups.csv", summaries)
    csvout(folder / "conditions.csv", by)
    csvout(folder / "pairs.csv", pairs)
    csvout(folder / "cooldown-pairs.csv", paired_cold)
    csvout(folder / "gaps.csv", gaps_out)
    write(folder / "summary.json", catalog)
    write(folder / "failures.json", [r for r in all_trials if not r["clean"]])
    return catalog


def load_stage(stage, folder, device):
    actual, raw = audit(stage, folder, device)
    predicted = rows(folder / (stage + "-sim.jsonl.gz"))
    gaps(stage, folder, actual, raw, predicted, device)
    data = [
        ("live", stage, [describe(t, raw.get(t["id"], {}), "live") for t in actual]),
        ("sim", stage, [describe(t, t, "sim") for t in predicted]),
    ]
    return data, (actual, raw, predicted)
