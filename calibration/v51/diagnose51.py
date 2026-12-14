"""Agreement on physical roles versus actions. No comparison silently remaps A/B."""

from collections import Counter
from statistics import median
from common51 import OUT, read, write, csvread, csvout
from tables51 import stats


def consistency(folder, packages):
    by_arm = {}
    records = []
    fails = []
    threats = []
    for stage, (trials, raw, sim) in packages.items():
        for t, s in zip(trials, sim, strict=True):
            i = t["id"]
            arm = t.get("arm", t["policy"])
            first = raw[i]
            both = not (t["summary"]["technical"] or s["summary"]["technical"])
            label = t["cohort"]
            a = t["summary"]
            b = s["summary"]
            meta = dict(stage=stage, id=i, arm=arm, name=t["name"], rep=t["rep"], cohort=label)
            info = by_arm.setdefault((label, arm), Counter())
            info["n"] += 1
            if both:
                info["valid"] += 1
                info["same_near"] += t["near"] == s["near"]
                info["same_choice"] += t["slot"] == s["slot"]
                info["same_open_action"] += (
                    first["decisions"][0]["code"] == s["decisions"][0]["code"]
                )
                synced = True
                for d, q in zip(first["decisions"], s["decisions"], strict=False):
                    same_key = d["code"] == q["code"]
                    if all(d["available"]) and all(q["available"]):
                        info["shared_windows"] += 1
                        info["agree_target"] += d["selected"] == q["selected"]
                        info["agree_key"] += same_key
                        if synced:
                            info["windows_before_divergence"] += 1
                            info["synced_target"] += d["selected"] == q["selected"]
                            info["synced_key"] += same_key
                    synced &= same_key
            if a["survivor_wind"] or b["survivor_wind"]:
                threats.append(
                    meta
                    | dict(
                        live_wind=a["survivor_wind"],
                        sim_wind=b["survivor_wind"],
                        live_kill=a["kill"],
                        post=a["post_loss"],
                        forced=a["forced"],
                        delay=a["hit_delay"],
                        first=a["first"],
                        second=a["second"],
                        survived=a["pressure_success"]
                        if "pressure_success" in a
                        else bool(a["kill"] and a["survivor_wind"] and not a["post_loss"]),
                    )
                )
            if t["policy"] == "idle" or (a["clean"] and b["clean"]):
                continue
            v = first.get("frames", [])
            k = next((j for j, r in enumerate(v) if r["loss"]), None)
            j = next((j for j, r in enumerate(s["frames"]) if r["loss"]), None)
            reason = (
                "invalid_live"
                if a["technical"]
                else "invalid_sim"
                if b["technical"]
                else "both_hurt"
                if k is not None and j is not None
                else "live_only"
                if k is not None
                else "sim_only"
            )
            pf = None
            if a["technical"]:
                from common51 import rows

                stream = rows(OUT / stage / t["file"])
                pf = next(
                    (
                        m + 1
                        for m, f in enumerate([r for r in stream if r["kind"] == "prep"])
                        if f["loss"]
                    ),
                    None,
                )
            fails.append(
                meta
                | dict(
                    label=reason,
                    prep_hurt=pf,
                    prefix_loss=t.get("prefix_loss"),
                    live_frame=k + 1 if k is not None else None,
                    sim_frame=j + 1 if j is not None else None,
                    source=[e[0] for e in v[k]["contacts"] if e[2] > 0] if k is not None else [],
                    live_loss=a["loss"],
                    sim_loss=b["loss"],
                    live_cd=round(first["initial"]["cd"] * 42) if first else None,
                    sim_cd=round(s["initial"]["cd"] * 42),
                    live_first=t.get("slot"),
                    sim_first=s["slot"],
                    file=t.get("file"),
                )
            )
    for (cohort, arm), v in sorted(by_arm.items()):
        records.append(
            dict(
                cohort=cohort,
                arm=arm,
                **{
                    k: v[k]
                    for k in "n valid same_near same_choice same_open_action shared_windows agree_target agree_key windows_before_divergence synced_target synced_key".split()
                },
            )
        )
    csvout(folder / "agreement.csv", records)
    csvout(folder / "failure-index.csv", fails)
    csvout(folder / "surviving-wind.csv", threats)


def opening_transfer(folder):
    p = csvread(folder / "new-choices.csv")
    trace = []
    for a in p:
        if a["domain"] != "live":
            continue
        b = next(
            t for t in p if t["domain"] == "sim" and t["name"] == a["name"] and t["rep"] == a["rep"]
        )
        eligible = a["preference"] in ("near", "far") and b["preference"] in ("near", "far")
        trace.append(
            dict(
                name=a["name"],
                rep=a["rep"],
                live=a["preference"],
                sim=b["preference"],
                distinct=eligible,
                direction_match=a["preference"] == b["preference"] if eligible else None,
                same_live_rank=a["same_rank"],
                learned_role=a["first_role"],
                sim_role=b["first_role"],
            )
        )
    csvout(folder / "preference-transfer.csv", trace)
    print(
        "fixed pair agreement",
        sum(r["direction_match"] is True for r in trace),
        sum(r["distinct"] for r in trace),
    )


def teaching_diagnostics(folder):
    from common51 import CFG
    import numpy as np

    q = csvread(OUT / "teacher/branches.csv")
    out = []
    with np.load(OUT / "teacher/examples.npz") as z:
        mask = z["weight"] >= 1
        truth = z["label"]
        outcomes = z["outcomes"]
        for t in sorted({int(r["tick"]) for r in q}):
            ids = np.array([int(r["index"]) for r in q if int(r["tick"]) == t])
            for name in ("keep", "swap", "tie", "ambiguous"):
                subset = [i for i in ids if q[i]["outcome"] == name]
                if not subset:
                    continue
                a = outcomes[subset]
                out.append(
                    dict(
                        t=t,
                        label=name,
                        n=len(subset),
                        branches=10 * len(subset),
                        hold_clean=int(a[:, :, 0, 1].sum()),
                        swap_clean=int(a[:, :, 1, 1].sum()),
                        hold_loss=int(a[:, :, 0, 2].sum()),
                        swap_loss=int(a[:, :, 1, 2].sum()),
                        hold_loss16=int(a[:, :, 0, 3].sum()),
                        swap_loss16=int(a[:, :, 1, 3].sum()),
                        hold_ticks=int(a[:, :, 0, 4].sum()),
                        swap_ticks=int(a[:, :, 1, 4].sum()),
                    )
                )
    csvout(folder / "teacher-by-time.csv", out)
