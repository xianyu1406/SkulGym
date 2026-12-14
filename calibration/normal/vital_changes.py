"""Report healing at stable max HP separately from simultaneous capacity
adjustments. Split is by timing, never by assumed equipment effect.
"""

from pathlib import Path
from collections import Counter
import re, gzip, csv, sys, json, hashlib, math

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import health, button, Archive

cap_re = re.compile(rb'"maxHp":([0-9.eE+-]+)')


def one(arc, n, v, audit):
    name = f"reports-normal/runs/{n}/{v['file']}"
    assert arc.hash(name) == v["sha256"] == audit["raw"]
    evidence = {r[0]: r for r in audit["health"]}
    prior = None
    events = []
    trial = Counter()
    count = 0
    cap = None
    with arc.open(name) as src, gzip.GzipFile(fileobj=src) as fp:
        for line in fp:
            if line.startswith(b'{"kind":"spawn"'):
                prior = line
                state = json.loads(line)["state"]
                cap = state["maxHp"]
                assert state["hp"] == cap == 100
                continue
            if not line.startswith(b'{"kind":"frame"'):
                continue
            count += 1
            m = cap_re.search(line)
            updated = float(m[1]) if m else None
            if updated != cap or count in evidence:
                pre = json.loads(prior)["state"]
                e = json.loads(line)
                post = e["state"]
                assert post["maxHp"] == updated and pre["maxHp"] == cap
                result, impacts, *_ = health(pre, post)
                bound = sum(x[1] for x in impacts)
                trial["contact_loss"] += bound
                if (
                    not impacts
                    and not post["events"]
                    and pre["taken"] == post["taken"]
                    and pre["hp"] == cap
                    and post["hp"] == updated
                    and updated < cap
                ):
                    trial["all_full_cap_debits"] += cap - updated
                receipt = next(
                    (
                        q["capacity_debit"]
                        for q in audit["transactions"]
                        if q.get("capacity_debit", {}).get("at") == count
                    ),
                    None,
                )
                if receipt:
                    assert (
                        not post["events"]
                        and pre["taken"] == post["taken"]
                        and post["hp"] == math.ceil(pre["hp"] * post["maxHp"] / pre["maxHp"])
                        and post["maxHp"] < pre["maxHp"]
                    )
                    assert result["loss"] == pre["hp"] - post["hp"] == receipt["amount"] > 0
                    trial["capacity_debit"] += result["loss"]
                    result["loss"] = 0.0
                if count in evidence:
                    q = evidence[count]
                    assert abs(q[4] - result["heal"]) < 0.001
                    assert abs(q[3] - result["loss"]) < 0.001
                    assert abs(q[5] - result["shield"]) < 0.001
                else:
                    assert not (result["loss"] or result["heal"] or result["shield"])
                event_class = "same_max"
                if updated != cap:
                    event_class = "coincident"
                    if cap > 0 and math.isclose(
                        post["hp"], math.ceil(pre["hp"] * updated / cap), abs_tol=0.0001
                    ):
                        event_class = "matches_ratio"
                trial["loss"] += result["loss"]
                trial["shield"] += result["shield"]
                trial["gain"] += result["heal"]
                trial["stable_max_gain" if cap == updated else "gain_at_max_change"] += result[
                    "heal"
                ]
                trial["max_gain"] += max(0, updated - cap)
                trial["max_loss"] += max(0, cap - updated)
                if updated != cap or result["heal"]:
                    related = [q for q in audit["transactions"] if 0 <= count - q["t"] <= 4]
                    events.append(
                        dict(
                            batch=n,
                            i=v["id"],
                            t=count,
                            chapter=pre["chapter"],
                            room=pre["room"],
                            before=pre["hp"],
                            after=post["hp"],
                            capacity_before=cap,
                            capacity_after=updated,
                            gain=result["heal"],
                            loss=result["loss"],
                            capacity_debit=receipt["amount"] if receipt else 0.0,
                            shield=result["shield"],
                            kind=event_class,
                            blocked=post["blocked"],
                            received=post["held"],
                            offer_added=",".join(k for x in related for k in x.get("added", [])),
                            coins_spent=sum(q.get("spent", 0) for q in related),
                        )
                    )
                cap = updated
            prior = line
    assert (
        count == audit["frames"]
        and abs(100 + trial["gain"] - trial["loss"] - trial["capacity_debit"] - audit["hp"]) < 0.001
    )
    assert abs(trial["loss"] - audit["life"]["loss"]) < 0.001
    assert abs(trial["gain"] - audit["life"]["heal"]) < 0.001
    assert abs(trial["shield"] - audit["life"]["shield"]) < 0.001
    assert abs(100 + trial["max_gain"] - trial["max_loss"] - cap) < 0.001
    return events, trial


def write(p, rows):
    if not rows:
        return
    with p.open("x", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def summarize(root, dest, groups):
    arc = Archive(root)
    target = root / "reports-normal/reviews" / dest
    target.mkdir(exist_ok=False, parents=True)
    records = []
    allrows = []
    for arg in groups:
        n, _, score = arg.partition("=")
        audit = arc.read(f"reports-normal/results/{n}/{score or 'audit'}.json")
        db = arc.read(f"reports-normal/runs/{n}/session.json")
        assert all(
            db[k] for k in ("matched", "removed", "game_exited", "isolated", "save_unchanged")
        )
        assert len(db["trials"]) == len(audit)
        for v, row in zip(db["trials"], audit, strict=True):
            assert row["id"] == v["id"]
            out = dict(batch=n, i=v["id"], seed=v["seed"], status=v["status"], raw=v.get("sha256"))
            fields = (
                "loss",
                "gain",
                "capacity_debit",
                "contact_loss",
                "all_full_cap_debits",
                "stable_max_gain",
                "gain_at_max_change",
                "shield",
                "max_gain",
                "max_loss",
            )
            if v["status"] == "technical":
                out.update({k: None for k in fields})
                out["hp"] = None
            else:
                data, summary = one(arc, n, v, row)
                records.extend(data)
                out.update({k: summary[k] for k in fields})
                out["hp"] = row["hp"]
                print(
                    n,
                    v["id"],
                    row["hp"],
                    out["loss"],
                    out["stable_max_gain"],
                    out["gain_at_max_change"],
                    out["shield"],
                    flush=True,
                )
            allrows.append(out)
    write(target / "changes.csv", records)
    write(target / "totals.csv", allrows)
    with (target / "verified.json").open("x", encoding="utf8") as f:
        json.dump(
            dict(
                code=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                inputs=groups,
                rows=len(allrows),
                deltas=len(records),
            ),
            f,
        )


if __name__ == "__main__":
    summarize(Path.cwd(), sys.argv[1], sys.argv[2:])
