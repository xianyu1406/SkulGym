"""First differences, outcomes after warnings, exposure and stratified error budgets."""

from common53 import *
from collections import Counter


def number(x):
    return float(x or 0)


def analyze(dest):
    trials = csvread(dest / "episodes.csv")
    cover = csvread(dest / "coverage.csv")
    shots = csvread(dest / "shots.csv")
    acts = csvread(dest / "actions.csv")
    sources = csvread(dest / "sources.csv")
    outcomes = []
    for tag, a in group([q for q in acts if q["phase"] == "exam"], "id"):
        q = next(t for t in trials if t["phase"] == "exam" and t["id"] == tag["id"])
        if not int(q["valid"]):
            continue
        old = [p for p in shots if p["phase"] == "exam" and p["id"] == q["id"]]
        hits = [p for p in sources if p["phase"] == "exam" and p["id"] == q["id"]]
        for p in old:
            if not int(p["alarm"]) and not p["contact"]:
                continue
            notices = [
                w
                for w in a
                if int(w["eta"])
                and int(w["tick"]) >= int(p["first"])
                and int(w["tick"]) <= int(p["last"])
            ]
            actual = [
                h
                for h in hits
                if h["cause"] == "keeper" and p["src"] == h["src"] and p["shot"] == h["shot"]
            ]
            k = int(p["contact"]) if p["contact"] else int(p["last"]) + 1
            gap = [w for w in notices if k - 16 <= int(w["tick"]) < k]
            hit_total = sum(number(h["amount"]) for h in actual)
            evasive = any(h["evading"] == "True" for h in actual)
            edits = [w for w in notices if w["changed"] == "True"]
            outcomes.append(
                dict(
                    id=q["id"],
                    arm=q["arm"],
                    name=q["name"],
                    rep=q["rep"],
                    src=p["src"],
                    shot=p["shot"],
                    alarm=p["alarm"],
                    overlap=p["mixed"],
                    cooldown=p["cooldown"],
                    forced=p["relay"],
                    contact=p["contact"],
                    keeper=hit_total,
                    evading=evasive,
                    melee_loss=q["melee_loss"],
                    simultaneous_warning_windows=len(notices),
                    nearby_windows=len(gap),
                    first_prediction=notices[0]["tick"] if notices else None,
                    first_change=edits[0]["tick"] if edits else None,
                    action=edits[0]["code"] if edits else None,
                    started_dash=sum(r["dash"] == "True" for r in gap),
                    first_ready=notices[0]["ready"] if notices else None,
                    reason="evaded"
                    if evasive
                    else "damage"
                    if hit_total
                    else "protected_contact"
                    if actual
                    else "censored"
                    if int(p["inflight"])
                    else "no_contact",
                )
            )
    csvout(dest / "alarm-cases.csv", outcomes)
    comparison = []
    for label in ["old", "spawn", "calibrated", "old-plain", "spawn-plain"]:
        v = [x for x in cover if x["phase"] == "exam" and x["mode"] == label]
        for k, rows in group(v, "seed", "arm"):
            keep = [q for q in rows if q["eligible"] == "1"]
            comparison.append(
                k
                | dict(
                    mode=label,
                    n=len(rows),
                    valid=len(keep),
                    clean=sum(int(q["sim_clean"]) for q in rows),
                    matched_clean=sum(int(q["sim_clean"]) for q in keep),
                    true_clean=sum(int(q["live_clean"]) for q in keep),
                    sim_loss=sum(number(q["sim_loss"]) for q in keep),
                    real_loss=sum(number(q["real_loss"]) for q in keep),
                    sim_cover=sum(int(q["sim_coverage"]) > 0 for q in keep),
                    true_cover=sum(int(q["real_coverage"]) > 0 for q in keep),
                )
            )
    csvout(dest / "factorial.csv", comparison)
    fair = []
    # Exclude a row from all variants equally when any one starting state was invalid.
    selected = [
        q for q in cover if q["phase"] == "exam" and q["mode"] in ("old", "spawn", "calibrated")
    ]
    for tag, rows in group(selected, "seed"):
        ids = {q["id"] for q in rows}
        common = ids - {q["id"] for q in rows if q["eligible"] == "0"}
        for mode, subset in group([v for v in rows if v["id"] in common], "mode"):
            pairs = Counter(
                (int(v["real_coverage"]) > 0, int(v["sim_coverage"]) > 0) for v in subset
            )
            tp, fp, fn, tn = [
                pairs[a, b] for a, b in ((True, True), (False, True), (True, False), (False, False))
            ]
            fair.append(
                tag
                | mode
                | dict(
                    n=len(common),
                    both=tp,
                    extra=fp,
                    lost=fn,
                    neither=tn,
                    recall=tp / max(1, tp + fn),
                    precision=tp / max(1, tp + fp),
                    f1=2 * tp / max(1, 2 * tp + fn + fp),
                    total_frame_error=sum(
                        abs(int(v["sim_coverage"]) - int(v["real_coverage"])) for v in subset
                    ),
                )
            )
    csvout(dest / "coverage-common.csv", fair)
    measures = []
    align = csvread(dest / "actors.csv")
    # Same sampled trial, actor and time horizon are always retained by both sides.
    for tag, v in group(
        [t for t in align if t["phase"] == "exam" and t["goal"] == "1"], "seed", "variant"
    ):
        for event in ("wind", "turn", "lock", "interrupted", "strike", "contact", "reengage"):
            pairs = [
                (int(q[event + "_first_live"]), int(q[event + "_first_sim"]))
                for q in v
                if q[event + "_first_live"] and q[event + "_first_sim"]
            ]
            measures.append(
                tag
                | dict(
                    event=event,
                    n=len(v),
                    both=len(pairs),
                    exact=sum(a == b for a, b in pairs),
                    within2=sum(abs(a - b) <= 2 for a, b in pairs),
                    missing=sum(
                        bool(q[event + "_first_live"]) and not q[event + "_first_sim"] for q in v
                    ),
                    extra=sum(
                        not q[event + "_first_live"] and bool(q[event + "_first_sim"]) for q in v
                    ),
                    mae=sum(abs(a - b) for a, b in pairs) / max(1, len(pairs)),
                    median=float(np.median([b - a for a, b in pairs])) if pairs else None,
                )
            )
    csvout(dest / "first-events.csv", measures)


if __name__ == "__main__":
    analyze(OUT / "results")
