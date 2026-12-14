from common54 import *
from threat53 import actors
from recheckA import audit, measure
from flight54 import fit, trial
from evidence54 import receipt


def geometry_check(shots):
    results = []
    for method in ["base", "new"]:
        actual = sum(r["contact"] is not None for r in shots)
        preds = sum(r[method] is not None for r in shots)
        matched = [
            abs(q["contact"] - q[method])
            for q in shots
            if q["contact"] is not None
            and q[method] is not None
            and abs(q["contact"] - q[method]) <= 2
        ]
        results.append(
            dict(
                method=method,
                observed=actual,
                matched=len(matched),
                miss=actual - len(matched),
                extra=preds - len(matched),
                mae=float(np.mean(matched)) if matched else None,
            )
        )
    return results


def assess(out):
    out.mkdir(exist_ok=True, parents=True)
    calibration = fit(out)
    frozen = read(OUT / "A-lock.json")
    verify(frozen["files"])
    sessions = refphase("A")
    assert len(sessions) == frozen["n"] == 300
    nets = actors(True)
    events = []
    windows = []
    shots = []
    decisions = []
    roster = []
    holds = []
    index = []
    archive = gzip.open(
        out / "A-timeline.jsonl.gz", "wt", encoding="utf8", compresslevel=3, newline="\n"
    )
    for order, t in zip(read(OUT / "A-order.json"), sessions, strict=True):
        assert all(t[k] == v for k, v in order.items())
        tape = audit("A", t, nets)
        m = measure("A", t, tape)
        tag = dict(
            panel="A",
            id=t["id"],
            arm=t["arm"],
            seed=t["seed"],
            name=t["name"],
            rep=t["rep"],
            group=t["group"],
            file=t["file"],
            sha256=t["sha256"],
            status=t["status"],
        )
        index.append(tag)
        if not tape or not m["valid"]:
            roster.append(tag | m)
            continue
        data = list(stream(OUT / "A" / t["file"]))
        q, ss, h = trial(t, data, calibration)
        spawn = data[0]["state"]
        actor = entities(spawn)
        locs = [next(v["x"] - spawn["x"] for v in actor if v["uid"] == u) for u in t["ids"]]
        archive.write(
            say(
                dict(
                    id=t["id"],
                    name=t["name"],
                    arm=t["arm"],
                    seed=t["seed"],
                    rep=t["rep"],
                    ids=t["ids"],
                    spawn=locs,
                    start=tape["initial"],
                    frames=tape["frames"],
                    decisions=[
                        {k: v for k, v in d.items() if k != "obs"} for d in tape["decisions"]
                    ],
                )
            )
            + "\n"
        )
        windows += q
        shots += ss
        holds += h
        total = Counter()
        for tick, f in enumerate(tape["frames"], 1):
            for k, move, dmg, evade, immune, kind in f["contacts"]:
                source = "ranged" if kind == "ForestKeeper" else "target" if 0 <= k < 3 else "extra"
                total[source] += dmg
                events.append(
                    tag
                    | dict(
                        tick=tick,
                        slot=k,
                        source=source,
                        kind=kind,
                        move=move,
                        loss=dmg,
                        evade=evade,
                        immune=immune,
                    )
                )
        assert sum(total.values()) == m["loss"]
        m["evaded"] = sum(int(q["evade"]) for q in events if q["id"] == t["id"])
        m.update(
            ranged=total["ranged"],
            target=total["target"],
            extra=total["extra"],
            holds=sum(r["held"] for r in h),
            risk=len(h),
            canceled=sum(r["capped"] for r in h),
            following=sum(r["loss"] for r in ss),
            contacts_FK=sum(r["contact"] is not None for r in ss),
            dodge_FK=sum(r["evade"] for r in ss),
            missed_window=sum(
                r["loss"] > 0
                for r in ss
                if not any(
                    w["orb"] == r["orb"]
                    and w["src"] == r["src"]
                    and w["generation"] == r["generation"]
                    and w["dash_union"]
                    and w["label"] == "positive"
                    for w in q
                )
            ),
        )
        roster.append(tag | m)
        for d in tape["decisions"]:
            j = d["t"]
            span = tape["frames"][j : j + 4]
            decisions.append(
                tag
                | {
                    c: d[c]
                    for c in [
                        "t",
                        "slot",
                        "original",
                        "proposed",
                        "code",
                        "held",
                        "hold_cap",
                        "eta",
                        "cancel_risk",
                    ]
                }
                | dict(
                    locked=int(
                        tape["initial"]["mode"].startswith("Attack")
                        if j == 0
                        else tape["frames"][j - 1]["mode"].startswith("Attack")
                    ),
                    received=sum(f["loss"] for f in span),
                    starts=sum(f["swing"] > 0 for f in span),
                    dashes=sum(f["dash"] for f in span),
                )
            )
    archive.close()
    for name, rows in [
        ("A", roster),
        ("A-index", index),
        ("A-actions", decisions),
        ("A-contacts", events),
        ("A-windows", windows),
        ("A-shots", shots),
        ("A-holds", holds),
        ("A-geometry", geometry_check(shots)),
    ]:
        csvout(out / (name + ".csv"), rows)
    metrics = []
    ix = {(r["id"], r["src"], r["orb"], r["generation"]): r for r in shots}
    for method in (
        "static",
        "trend",
        "wait",
        "attack",
        "walk_left",
        "walk_right",
        "dash",
        "planned",
        "union",
        "dash_union",
        "motion_union",
    ):
        selected = [q for q in windows if q[method]]

        def distinct(v):
            return {(q["id"], q["src"], q["orb"], q["generation"]) for q in v}

        pos = [w for w in selected if w["label"] == "positive"]
        timely = [w for w in pos if w["loss"] > 0 and w["lead"] >= 4]
        metrics.append(
            dict(
                method=method,
                windows=len(selected),
                positive=len(pos),
                negative=sum(r["label"] == "negative" for r in selected),
                censored=sum(r["label"] == "censored" for r in selected),
                shots=len(distinct(selected)),
                hits=sum(r["loss"] > 0 for r in shots),
                any_hit=len(distinct([q for q in pos if q["loss"] > 0])),
                early=len(distinct(timely)),
                observed_contacts=len(distinct(pos)),
            )
        )
    csvout(out / "forecast.csv", metrics)
    print("A", len(roster), len(windows), len(holds), geometry_check(shots), flush=True)
    return roster


if __name__ == "__main__":
    assess(OUT / "results")
