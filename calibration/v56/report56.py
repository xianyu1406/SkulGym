"""Aggregate every outcome, including technical failures. Separate development and holdout."""

from common56 import *
from score56 import build, total, geometry
from allocation56 import MAIN, DEVELOP
from play56 import render
from statistics import mean, median
from concurrent.futures import ProcessPoolExecutor


def n(r, k):
    return float(r[k] or 0)


METRICS = "success first death timeout stall weighted loss heal shield overflow repeat_hp external_repeat fall_hp kills interventions stationary_jump second_hit second_exit".split()


def sign(vals):
    pos = sum(q > 0 for q in vals)
    neg = sum(q < 0 for q in vals)
    n = pos + neg
    return dict(
        positive=pos,
        tie=len(vals) - n,
        negative=neg,
        sign_p=round(min(1, 2 * sum(math.comb(n, j) for j in range(min(pos, neg) + 1)) / 2**n), 6),
        mean=round(mean(vals), 5),
    )


def compare(data, dest):
    episodes = data["episodes"]
    pairs = []
    effects = []
    report = []
    for label, rows in group(episodes, "phase", "seed"):
        by = {q["arm"]: q for q in rows}
        a = by["A"]
        assert len(by) == len(rows)
        if len(rows) == 4:
            for name, weights in [
                ("route", (-0.5, 0.5, -0.5, 0.5)),
                ("risk", (-0.5, -0.5, 0.5, 0.5)),
                ("interaction", (1, -1, -1, 1)),
            ]:
                v = label | dict(room=a["start"], effect=name)
                for field in METRICS:
                    v[field] = sum(w * n(by[arm], field) for w, arm in zip(weights, "ABCD"))
                effects.append(v)
        for arm, r in by.items():
            if arm == "A":
                continue
            values = {k: n(r, k) - n(a, k) for k in METRICS}
            pairs.append(
                label
                | dict(
                    room=a["start"],
                    arm=arm,
                    ref=a["id"],
                    case=r["id"],
                    matched_geometry=a["first_geometry"] == r["first_geometry"],
                    matched_actors=a["composition"] == r["composition"],
                    base=a["status"],
                    result=r["status"],
                    before=a["success"],
                    after=r["success"],
                    **values,
                )
            )
    for rows, column in [(pairs, "arm"), (effects, "effect")]:
        for label, block in group(rows, "phase", column):
            for field in METRICS:
                for unit in ("seed", "room"):
                    vals = [mean(n(v, field) for v in b) for _, b in group(block, unit)]
                    report.append(
                        dict(
                            phase=label["phase"],
                            branch=label[column],
                            measure=field,
                            unit=unit,
                            units=len(vals),
                            **sign(vals),
                        )
                    )
    for key, rows in [("paired", pairs), ("factorial", effects), ("contrasts", report)]:
        csvout(dest / (key + ".csv"), rows)


def observations(data, dest):
    old = csvread(V55 / "results/rooms.csv")
    live = [r for r in data["rooms"] if r["phase"] in ("dev", "pilot")]
    known_geom = {r["start_signature"] for r in old + live}
    known_sets = {r["composition"] for r in old + live}
    records = []
    history = {r["room"] for r in old + live}
    history.update(r["next_map"] for r in old + live)
    for r in data["rooms"]:
        if r["phase"] not in (*MAIN, "safety", "novelchain", "strict"):
            continue
        records.append(
            {
                k: r[k]
                for k in "phase id level seed arm room success start_signature first_signature composition loss heal exit_hp".split()
            }
            | dict(
                old_seed=int(r["seed"]) in {int(q["seed"]) for q in old},
                novel_map=r["room"] not in history,
                novel_initial=r["start_signature"] not in known_geom,
                novel_enemy_set=bool(r["composition"]) and r["composition"] not in known_sets,
            )
        )
    csvout(dest / "coverage.csv", records)
    groups = []
    for col in ("old_seed", "novel_map", "novel_initial", "novel_enemy_set"):
        for label, block in group(records, "phase", "level", "arm", col):
            groups.append(
                dict(
                    phase=label["phase"],
                    arm=label["arm"],
                    level=label["level"],
                    dimension=col,
                    value=label[col],
                    n=len(block),
                    success=sum(r["success"] for r in block),
                    initials=len({r["start_signature"] for r in block}),
                    enemy_sets=len({r["composition"] for r in block}),
                    loss=sum(r["loss"] for r in block),
                )
            )
    csvout(dest / "exposure.csv", groups)


def quality(data, dest):
    contact = data["health-events"]
    hist = csvread(OUT / "history/patterns.csv")
    # Fixed source positions are retrospective bins, never online observations.
    dominant = {}
    for k, v in group([r for r in hist if r["phase"] in ("S1", "F")], "room"):
        winner = max(v, key=lambda q: n(q, "repeat"))
        if n(winner, "repeat") >= 20:
            dominant[k["room"]] = (n(winner, "event_x"), n(winner, "event_y"))
    flow = []
    for item, block in group(data["rooms"], "phase", "arm", "room"):
        ids = {(q["id"], q["level"]) for q in block}
        h = [
            r
            for r in contact
            if r["phase"] == item["phase"]
            and (r["id"], r["level"]) in ids
            and r["external"]
            and r["damage"] > 0
        ]
        p = dominant.get(item["room"])
        local = [
            e
            for e in h
            if p and abs(e["event_x"] - p[0]) < 0.001 and abs(e["event_y"] - p[1]) < 0.001
        ]
        flow.append(
            item
            | dict(
                n=len(block),
                origin=p,
                total_loss=sum(r["loss"] for r in block),
                unbound=sum(r["damage"] for r in h),
                dominant=sum(e["damage"] for e in local),
                rest=sum(r["damage"] for r in h) - sum(e["damage"] for e in local),
                repeated=sum(e["damage"] for e in h if e["prior_external"] is not None),
                falls=sum(r["damage"] for r in h if not r["grounded_before"] and r["vy"] < 0),
                completed=sum(r["success"] for r in block),
                dead=sum(r["died"] for r in block),
                timeout=sum(r["terminal"] == "timeout" for r in block),
            )
        )
    csvout(dest / "redistribution.csv", flow)
    forecasts = []
    for k, part in group(data["episodes"], "phase", "arm"):
        v = total(part)
        obs = [
            q
            for q in data["predictions"]
            if q["phase"] == k["phase"] and q["arm"] == k["arm"] and q["lead"]
        ]
        forecasts.append(
            k
            | {
                key: v[key]
                for key in "n valid_windows first_contacts external_repeat_n recalled covered alerts positive late censored negative duplicates per1000 risk_dash risk_dash_accepted risk_jump risk_jump_accepted interventions".split()
            }
            | dict(
                lead_median=median(q["lead"] for q in obs) if obs else None,
                recall=round(v["recalled"] / v["external_repeat_n"], 6)
                if v["external_repeat_n"]
                else None,
            )
        )
    csvout(dest / "online-forecast.csv", forecasts)
    groups = []
    for r in data["episodes"]:
        if r["success"] and not r["death"] and not r["stall"] and r["eligible"] == r["both"]:
            continue
        leg = next(
            x
            for x in data["rooms"]
            if x["phase"] == r["phase"] and x["id"] == r["id"] and x["level"] == r["stage"]
        )
        category = (
            "unconfirmed"
            if not r["valid"]
            else "death"
            if r["death"]
            else "navigation"
            if r["stall"] or leg["result"] == "exit_route"
            else "incomplete"
            if not r["success"]
            else "receipt"
        )
        groups.append(
            {
                k: r[k]
                for k in "phase id arm seed start stage failure status success loss heal shield overflow kills gap".split()
            }
            | dict(
                category=category,
                room=leg["room"],
                at=leg["stall_at"],
                last_death=leg["last_kill"],
                last_wave=leg["zero_final"],
                remaining_criterion=leg["result"],
            )
        )
    csvout(dest / "failures.csv", groups)


def audit_frame(job):
    phase, t, dest = job
    path = dest / f"{phase}-{t['id']:04}.csv.gz"
    with gzip.open(path, "wt", encoding="utf8", newline="", compresslevel=2) as handle:
        out = csv.writer(handle)
        out.writerow(
            "t level x y vy floor airborne key held task route dash_cd dash_ready dash_start hp hp_loss heal shield shield_cost overflow taken raw_delta residual source_ids request signature outgoing max_hp hp_cap_rise".split()
        )
        i = 0
        gains = []
        for q in stream(OUT / phase / t["file"]):
            if q["kind"] == "spawn":
                prev = q["state"]
            if q["kind"] == "decision":
                d = q
            if q["kind"] != "frame":
                continue
            i += 1
            s = q["state"]
            b = q["ledger"]
            if b["heal"] or prev.get("maxHp") != s.get("maxHp"):
                gains.append(
                    dict(
                        phase=phase,
                        id=t["id"],
                        arm=t["arm"],
                        seed=t["seed"],
                        level=q["level"],
                        tick=i,
                        room=prev["map"],
                        pre_hp=prev["hp"],
                        hp=s["hp"],
                        gain=b["heal"],
                        before_max=prev.get("maxHp"),
                        max_hp=s.get("maxHp"),
                        cap_linked=int(s.get("maxHp", 0) > prev.get("maxHp", 0)),
                        inventory_change=prev["items"] != s["items"],
                        items=s["items"],
                    )
                )
            out.writerow(
                [
                    i,
                    q["level"],
                    s["footX"],
                    s["footY"],
                    s["vy"],
                    surface(s),
                    int(not s["grounded"]),
                    q["key"],
                    s["held"],
                    d["task"],
                    d["nav"],
                    prev["dashCd"],
                    prev["dashReady"],
                    int(q["dash"]),
                    s["hp"],
                    b["damage"],
                    b["heal"],
                    s["shield"],
                    b["shield"],
                    b["overflow"],
                    s["taken"],
                    b["taken"],
                    b["residual"],
                    typed([a["uid"] for a in b["contacts"]]),
                    d["t"],
                    geometry(prev) if i == d["t"] + 1 else "",
                    q["dealt"],
                    s.get("maxHp"),
                    int(s.get("maxHp", 0) > prev.get("maxHp", 0)),
                ]
            )
            prev = s
    return i, gains


def results(dest, panels):
    tab = build(dest, panels)
    from reconcile56 import correct

    correct(tab, dest)
    compare(tab, dest)
    observations(tab, dest)
    quality(tab, dest)
    print("comparisons complete", flush=True)
    traces = dest / "frames"
    traces.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=3) as pool:
        batch = list(pool.map(audit_frame, [(p, t, traces) for p in panels for t in trials(p)]))
        count = sum(r[0] for r in batch)
        gains = [v for _, g in batch for v in g]
        csvout(dest / "hp-increase.csv", gains)
        assert abs(sum(v["gain"] for v in gains) - sum(v["heal"] for v in tab["episodes"])) < 1.0e-6
    print("per-frame evidence", count, flush=True)
    from behavior56 import summarize

    summarize(tab, dest)
    from onset56 import measure

    measure(tab, dest)
    render(dest)
    render(dest, True)
    render(dest, focus=True)


if __name__ == "__main__":
    results(OUT / "results", read(OUT / "panels.json"))
