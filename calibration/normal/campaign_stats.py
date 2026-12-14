"""Comparable complete-start accounting. No censored successes or exclusions.
Every row belongs to its original roster, also when a run is interrupted.
"""

from basech import *
from collections import Counter, defaultdict
from statistics import mean
from proof import judge


def one(n, variant="audit"):
    data = getdata(n)
    reg = read(lockfile(n))
    assert data["lock"] == sha(lockfile(n)) and data["phase"] == n
    assert variant.replace("-", "").isalnum()
    auditlog = LOG / "results" / n / (variant + ".json")
    independent = read(auditlog)
    assert len(reg["plan"]) == len(data["trials"]) == len(independent)
    allrows = []
    lev = []
    gear = []
    old = set(reg.get("prior", ()))
    names = Counter()
    for v, start, r in zip(data["trials"], reg["plan"], independent, strict=True):
        assert r["seed"] == v["seed"] and r["id"] == v["id"]
        assert all(v[k] == u for k, u in start.items())
        grade = judge(r)
        evidence = grade["victory"]
        if v["status"] != "technical":
            assert r["raw"] == v["sha256"] and v["frames"] == r["frames"]
        zones = v.get("regions", [])
        p = zones[-1] if zones else {}
        seen = v["seed"] in old
        ident = dict(
            batch=n,
            i=v["id"],
            seed=v["seed"],
            previous=int(seen),
            panel=reg["kind"],
            sampling=reg["sample"],
        )
        row = ident | dict(
            status=v["status"],
            outcome=r.get("receipt"),
            cleared=int(evidence),
            issues=len(r["warnings"]),
            frames=v.get("frames"),
            rooms=len(zones),
            chapter=p.get("chapter"),
            scene=p.get("map"),
            life0=v.get("initial_hp"),
            final=v.get("hp"),
            lost=r.get("life", {}).get("loss", v.get("loss")),
            lost_logged=v.get("loss"),
            capacity_debit=r.get("life", {}).get("capacity_debit", v.get("capacity_debit", 0)),
            healed=r.get("life", {}).get("heal", v.get("heal")),
            shield=r.get("life", {}).get("shield", v.get("shield")),
            shield_logged=v.get("shield"),
            mistake=v.get("error"),
            data=v.get("sha256"),
        )
        for stage in range(1, 6):
            key = "Chapter" + str(stage)
            rooms = [z for z in zones if z["chapter"] == key]
            arrived = next((c for c in r.get("entries", []) if c["chapter"] == key), None)
            record = next((c for c in grade["stages"] if c["key"] == key), None)
            row["controlled" + str(stage)] = int(bool(arrived and arrived.get("ready") is not None))
            row["passed" + str(stage)] = int(
                bool(record and record.get("status") == "passed" and not grade["issues"])
            )
            row["mid" + str(stage)] = int(
                any(w["mid"] and w["zero"] and w["killed"] and w["exit"] and w != p for w in rooms)
            )
            row["boss" + str(stage)] = int(
                any(
                    w["boss"] or any(s.startswith("Leiana") for s in w["actor_types"])
                    for w in rooms
                )
            )
            if not rooms:
                continue
            follow = next(
                (c for c in r.get("entries", []) if c["chapter"] == "Chapter" + str(stage + 1)),
                None,
            )
            measured_rooms = [z for z in r.get("records", []) if z["chapter"] == key]
            loss = (
                sum(z["damage"] for z in measured_rooms)
                if measured_rooms
                else sum(z["loss"] for z in rooms)
            )
            gain = sum(z["heal"] for z in measured_rooms or rooms)
            before = rooms[0]["entry"]
            end = follow["hp"] if follow else v.get("hp")
            last = rooms[-1]
            transfer = follow["hp"] if follow and follow["ready"] is not None else None
            # A rejected attempt cannot inflate unconditional HP delivery.
            delivered = transfer if transfer is not None else 0
            lev.append(
                ident
                | dict(
                    chapter=key,
                    entered=int(bool(arrived)),
                    responded=row["controlled" + str(stage)],
                    decision_start=arrived.get("ready") if arrived else None,
                    first=rooms[0]["start"],
                    last=last["end"],
                    rooms=len(rooms),
                    active=sum(int(z["combat"]) for z in rooms),
                    mid=row["mid" + str(stage)],
                    boss=row["boss" + str(stage)],
                    passed=row["passed" + str(stage)],
                    before=before["hp"],
                    initial_cap=before["cap"],
                    loss=loss,
                    loss_logged=sum(z["loss"] for z in rooms),
                    heal=gain,
                    shield=sum(w["shield"] for w in r.get("records", []) if w["chapter"] == key)
                    if r.get("records")
                    else sum(w["shield"] for w in rooms),
                    shield_logged=sum(w["shield"] for w in rooms),
                    end_hp=end,
                    next_hp=transfer,
                    hp_delivery=delivered,
                    capacity_debit=sum(
                        rec.get("capacity_debit", 0)
                        for rec in r.get("records", [])
                        if rec["chapter"] == key
                    ),
                    net_balance=round(
                        before["hp"]
                        + gain
                        - loss
                        - sum(
                            rec.get("capacity_debit", 0)
                            for rec in r.get("records", [])
                            if rec["chapter"] == key
                        )
                        - end,
                        6,
                    )
                    if end is not None
                    else None,
                    bag="|".join(last["last"]["items"]),
                    essence=last["last"]["essence"],
                    max_hp=last["last"]["cap"],
                    last_scene=last["map"],
                )
            )
        for z in r.get("transactions", []):
            gear.append(
                ident
                | dict(
                    t=z["t"],
                    room=z["room"],
                    kind=z["kind"],
                    spent=z.get("spent", 0),
                    plus="|".join(z.get("added", [])),
                    minus="|".join(z.get("removed", [])),
                    receipt=typed(z.get("confirmation")),
                    change=typed(z.get("updates")),
                )
            )
        allrows.append(row)
    summary = dict(
        batch=n,
        signature=reg["signature"],
        lock=data["lock"],
        file=sha(auditlog),
        attempts=len(allrows),
        seen=sum(r["previous"] for r in allrows),
        status=Counter(r["status"] for r in allrows),
        frames=sum(r["frames"] or 0 for r in allrows),
        entered=[sum(v["controlled" + str(k)] for v in allrows) for k in range(1, 6)],
        passed=[sum(v["passed" + str(k)] for v in allrows) for k in range(1, 6)],
        audit_warnings=sum(r["issues"] for r in allrows),
        verified=sum(v["cleared"] for v in allrows),
    )
    return summary, allrows, lev, gear


def build(label, cohorts):
    dest = LOG / "reviews" / label
    dest.mkdir(exist_ok=False, parents=True)
    alltr = []
    levels = []
    transactions = []
    groups = []
    for n in cohorts:
        q, rows, a, b = one(n)
        groups.append(q)
        alltr += rows
        levels += a
        transactions += b
        print(n, q["attempts"], q["seen"], q["entered"], q["passed"], q["status"], q["verified"])
    csvout(dest / "attempts.csv", alltr)
    csvout(dest / "chapters.csv", levels)
    csvout(dest / "inventory.csv", transactions)
    seal(dest / "groups.json", groups)
    anomalies = [q for q in levels if q["net_balance"] is None or abs(q["net_balance"]) > 0.001]
    result = dict(
        source=manifest([Path(__file__), BASE / "audit.py", BASE / "proof.py"]),
        samples=cohorts,
        attempts=len(alltr),
        frames=sum(q["frames"] for q in groups),
        verified=sum(q["verified"] for q in groups),
        audit_warnings=sum(q["audit_warnings"] for q in groups),
        debit_residuals=anomalies,
        hashes=manifest([p for p in dest.iterdir() if p.is_file()]),
    )
    seal(dest / "index.json", result)
    print("balances", len(anomalies), "frames", result["frames"])


if __name__ == "__main__":
    build(sys.argv[1], sys.argv[2:])
