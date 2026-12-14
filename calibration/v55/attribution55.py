"""Post-hoc summaries of action arbitration and alert timing. No online imports."""

from common55 import *


def annotate(a, dest, incoming):
    def number(r, k):
        return float(r[k] or 0)

    notices = defaultdict(list)
    tally = defaultdict(Counter)
    for d in csvread(dest / "decisions.csv"):
        t = number(d, "t")
        if d["impact"] == "True" or number(d, "eta") > 0:
            notices[d["phase"], d["id"], d["level"]].append(t)
        b = tally[d["phase"], d["arm"], d["task"]]
        b["decisions"] += 1
        b["network"] += bool(d["low"])
        b["network_match"] += bool(d["low"] and d["key"] == d["low"])
        b["redirected"] += bool(d["base"] != d["key"])
        b["interrupted"] += bool(d["defense"] and d["defense"] != "none" and d["base"] != d["key"])
        b["restored"] += bool(d["resume"] and d["resume"] == d["task"])
        b["replanned"] += bool(d["resume"] and d["resume"] != d["task"])
        b["cash_or_door"] += d["key"] == "98"
    csvout(
        dest / "arbitration.csv",
        [dict(phase=p, arm=arm, task=t, **c) for (p, arm, t), c in sorted(tally.items())],
    )
    for e in incoming:
        q = notices[e["phase"], e["id"], e["level"]]
        e["recent_alert"] = any(1 <= number(e, "t") - t <= 12 for t in q)
    csvout(
        dest / "alert-coverage.csv",
        [
            k
            | dict(
                hp=sum(number(q, "hp") for q in v),
                with_alert=sum(number(q, "hp") for q in v if q["recent_alert"]),
                events=sum(number(q, "hp") > 0 for q in v),
                zero_cost=sum(number(q, "hp") == 0 for q in v),
            )
            for k, v in group(incoming, "phase", "arm")
        ],
    )
    links = []
    for name, original in [("N", "S1"), ("L", "T1"), ("U", "K1")]:
        for row in a:
            if row["phase"] != name:
                continue
            ref = next(
                (
                    q
                    for q in a
                    if q["phase"] == original
                    and q["seed"] == row["seed"]
                    and q["arm"] == row["arm"]
                ),
                None,
            )
            if not ref:
                continue
            links.append(
                dict(
                    phase=name,
                    seed=row["seed"],
                    family=row["room"],
                    before=original,
                    prior_id=ref["id"],
                    id=row["id"],
                    original=ref["success"],
                    with_sensor=row["success"],
                    prior_loss=ref["loss"],
                    loss=row["loss"],
                    prior_hp=ref["hp_per_assignment"],
                    hp=row["hp_per_assignment"],
                    old_stall=ref["stuck"],
                    stall=row["stuck"],
                    matched=row["start_signature"] == ref["start_signature"],
                    same_composition=row["composition"] == ref["composition"],
                )
            )
    if links:
        csvout(dest / "followup.csv", links)
