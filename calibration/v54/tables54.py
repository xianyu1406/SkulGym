"""One denominator per assigned case and one observation per actual event."""

from common54 import *
from metrics54 import qtile, session, replay, measure, weights
from adjust54 import Alternate
from pilot54 import Board
from reportA import assess
from temporal54 import run as timing


def aggregate(v):
    a = [q for q in v if q["valid"]]
    w = [q for q in a if q["win"]]

    def total(k):
        return sum(q.get(k) or 0 for q in a)

    out = {
        k: total(k)
        for k in (
            "win clean loss before full ranged target extra keeper other archer post1 post2 damage miss cast dash requests switches changed effective temp defensive_switch "
            "choices first_ranged first_archer first_hit_selected archer_hit_first archer_killed_first wrong warnings multi contact hostile evaded jumps land replan holds risk "
            "contacts_FK dodge_FK after_ticks after_inputs after_damage after_kills after_loss after_switch exit"
        ).split()
    }
    time = [q["duration"] for q in w]
    return dict(
        assigned=len(v),
        valid=len(a),
        **out,
        worst=max([q["loss"] for q in a], default=None),
        tail=qtile([q["loss"] for q in a], 95),
        median=qtile(time),
        p95=qtile(time, 95),
        nwin=len(w),
        timeout=sum(q["status"] == "timeout" for q in v),
        technical=sum(q["status"] == "technical" for q in v),
        assigned_loss=sum(q.get("loss", 0) for q in v),
        clean_assigned=out["clean"] / len(v),
        clean_valid=out["clean"] / len(a) if a else None,
        miss_rate=out["miss"] / out["cast"] if out["cast"] else None,
        wrong_rate=out["wrong"] / out["choices"] if out["choices"] else None,
        first_hit=qtile([r["first_hit"] for r in a if r.get("first_hit")]),
        first_kill=qtile([r["first_kill"] for r in a if r.get("first_kill")]),
        archer_hit=qtile([r["first_archer_hit"] for r in a if r.get("first_archer_hit")]),
        archer_death=qtile([r["first_archer_death"] for r in a if r.get("first_archer_death")]),
        recovered=qtile([r["after_hit"] for r in a if r.get("after_hit")]),
    )


def contrasts(out, table):
    stats = []
    detail = []
    for label, part in group(table, "phase"):
        idx = {(q["name"], q["arm"], q["rep"]): q for q in part}
        arms = sorted(set(x["arm"] for x in part))
        for a in arms:
            for b in arms:
                if a == b:
                    continue
                pairs = []
                for x in part:
                    if x["arm"] != a:
                        continue
                    y = idx.get((x["name"], b, x["rep"]))
                    if not y:
                        continue
                    valid = bool(x["valid"] and y["valid"])
                    p = label | dict(
                        a=a,
                        b=b,
                        name=x["name"],
                        seed=x["seed"],
                        rep=x["rep"],
                        left=x["id"],
                        right=y["id"],
                        valid=valid,
                    )
                    for field in (
                        "win",
                        "clean",
                        "loss",
                        "duration",
                        "miss",
                        "dash",
                        "post1",
                        "post2",
                        "after_kills",
                        "after_loss",
                        "after_damage",
                    ):
                        if (
                            field not in x
                            or field not in y
                            or field not in ("win", "clean")
                            and not valid
                            or field == "duration"
                            and not (x["win"] and y["win"])
                        ):
                            p[field] = None
                        else:
                            p[field] = (x[field] - y[field]) * (
                                1
                                if field in ("win", "clean", "after_kills", "after_damage")
                                else -1
                            )
                    for side, r in [("a", x), ("b", y)]:
                        for field in (
                            "start_x",
                            "start_y",
                            "start_cd",
                            "initial",
                            "first_class",
                            "loss",
                            "selected_hit",
                            "first_kill_class",
                        ):
                            p[side + "_" + field] = r.get(field)
                    detail.append(p)
                    pairs.append(p)
                for z in (0, *sorted({x["seed"] for x in pairs})):
                    for field in (
                        "win",
                        "clean",
                        "loss",
                        "duration",
                        "miss",
                        "dash",
                        "post1",
                        "post2",
                        "after_kills",
                        "after_loss",
                        "after_damage",
                    ):
                        keep = [
                            q for q in pairs if (not z or q["seed"] == z) and q[field] is not None
                        ]
                        if not keep:
                            continue
                        for unit, vals in [
                            ("rep", [r[field] for r in keep]),
                            (
                                "start",
                                [sum(q[field] for q in sub) for _, sub in group(keep, "name")],
                            ),
                        ]:
                            pos = sum(v > 0 for v in vals)
                            neg = sum(v < 0 for v in vals)
                            stats.append(
                                label
                                | dict(
                                    seed=z,
                                    a=a,
                                    b=b,
                                    metric=field,
                                    unit=unit,
                                    n=len(vals),
                                    better=pos,
                                    same=len(vals) - pos - neg,
                                    worse=neg,
                                    advantage=sum(vals),
                                    sign_p=min(
                                        1.0,
                                        2
                                        * sum(
                                            math.comb(pos + neg, i)
                                            for i in range(min(pos, neg) + 1)
                                        )
                                        / 2 ** (pos + neg),
                                    ),
                                )
                            )
    csvout(out / "paired.csv", detail)
    csvout(out / "paired-summary.csv", stats)


def reports(out, phases=("A", "B", "C", "D", "X", "E"), full=True):
    out.mkdir(exist_ok=True, parents=True)
    table = []
    choices = []
    ledger = []
    signals = []
    fail = []
    index = []
    types = []
    if "A" in phases:
        a = assess(out)
        for r in a:
            r.update(
                duration=r["frames"],
                before=r["loss"],
                full=r["frames"],
                requests=r.get("request", 0),
                contact=r.get("contact", 0),
                evaded=r["evaded"],
                damage=r["total_dealt"],
            )
        table.extend(a)
        for q in csvread(out / "A-index.csv"):
            index.append(q | dict(phase="A"))
        if full:
            timing(out)
    net = weights()
    for phase in phases:
        if phase == "A":
            continue
        for t in session(phase):
            trace = replay(t, phase, net, Alternate if phase in ("X", "E", "R", "H") else Board)
            m, d, contacts, s = measure(t, phase, trace)
            table.append(m)
            choices.extend(d)
            ledger.extend(contacts)
            signals.extend(s)
            types.extend(
                dict(phase=phase, id=t["id"], uid=i, kind=z, goal=i in t["ids"])
                for i, z in trace["types"].items()
            )
            index.append(
                {
                    k: m[k]
                    for k in (
                        "phase",
                        "id",
                        "name",
                        "arm",
                        "rep",
                        "seed",
                        "group",
                        "status",
                        "file",
                    )
                }
                | dict(sha256=t["sha256"], error=t.get("error", ""))
            )
        print("verified", phase, len(table), len(choices), flush=True)
    for q in table:
        if not q["clean"] or q["phase"] in ("E", "R") and not q["exit"]:
            fail.append(q)
    for file, seq in [
        ("episodes", table),
        ("raw-index", index),
        ("identities", types),
        ("choices", choices),
        ("events", ledger),
        ("clear-signals", signals),
        ("failures", fail),
    ]:
        csvout(out / (file + ".csv"), seq)
    for file, fields in [
        ("overall", []),
        ("rooms", ["seed"]),
        ("groups", ["group"]),
        ("programs", ["name"]),
    ]:
        csvout(
            out / (file + ".csv"),
            [meta | aggregate(v) for meta, v in group(table, "phase", "arm", *fields)],
        )
    contrasts(out, table)
    return table


if __name__ == "__main__":
    reports(OUT / "results")
