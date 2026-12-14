"""Generate a self-contained, interactive audit chart, without frame images."""

from basech import *
from normal_update import item
from proof import judge, linked
from collections import Counter


def interpret(spec):
    n, report = item(spec)
    db = getdata(n)
    reg = read(lockfile(n))
    scores = LOG / "results" / n / (report + ".json")
    raw = read(LOG / "results" / n / "audit.json")
    verified = read(scores)
    assert len(db["trials"]) == len(reg["plan"]) == len(verified)
    assert db["lock"] == sha(lockfile(n))
    records = []
    for trial, expected, row, original in zip(
        db["trials"], reg["plan"], verified, raw, strict=True
    ):
        idx = trial["id"]
        assert all(trial[k] == v for k, v in expected.items())
        assert idx == row["id"] and trial["seed"] == row["seed"]
        verdict = judge(row)
        trace = dict(
            batch=n,
            i=idx,
            key=f"{n}/{idx}",
            seed=trial["seed"],
            original=trial["seed"] not in reg.get("prior", []),
            group=reg["kind"],
            result=trial["status"],
            raw_issues=original.get("warnings"),
            issues=row["warnings"],
            eligible=not row["warnings"] and trial["status"] != "technical",
            win=verdict["victory"],
            report=report,
            sha=trial.get("sha256"),
            frames=trial.get("frames"),
            receipt=row.get("receipt"),
            rooms=[],
            stages=[],
            entry=[],
            shield=None,
            hp=trial.get("hp"),
            loss=None,
            healing=None,
            cap_loss=None,
            changes=[],
            verified=0,
            full_replay=False,
        )
        records.append(trace)
        if trial["status"] == "technical":
            continue
        assert sha(batch(n) / trial["file"]) == trace["sha"] == row["raw"]
        replay = LOG / "recomputed" / n / f"redact-{idx}.json"
        if replay.exists():
            meta = read(replay)
            assert (
                meta["redacted"]
                and meta["source"] == row["raw"]
                and meta["policy"] == reg["signature"]
            )
            trace.update(
                verified=meta["checked"],
                full_replay=meta["entire"] and meta["checked"] == trial["frames"],
            )
        rooms = {q["room"]: q for q in trial["regions"]}
        result = []
        for z in row["records"]:
            old = rooms.get(z["room"], {})
            before = z["start"]
            end = z["after"]
            actual = [q for q in z["actors"] if q["maxhp"] >= 250]
            big = [
                dict(
                    id=q["uid"],
                    enemy=q["name"],
                    hp=round(q["maxhp"], 1),
                    last=round(q["hp"], 1) if q.get("hp") is not None else None,
                    debit=round(q["attributed"], 2),
                    kill=q.get("killed"),
                    verified=linked(q),
                )
                for q in actual
            ]
            result.append(
                dict(
                    id=z["room"],
                    chapter=int(z["chapter"][-1]),
                    level=z["name"],
                    kind=old.get("kind", "unknown"),
                    t=z["first"],
                    end=z["last"],
                    hp0=before["hp"],
                    hp=end["hp"],
                    cap=end["maxHp"],
                    wallet=end["gold"],
                    loss=z["damage"],
                    shield=z["shield"],
                    gain=z["heal"],
                    capacity=z.get("capacity_debit", 0.0),
                    damage=round(z["output"], 2),
                    zero=z["zero"],
                    exit=(z.get("door") or {}).get("t"),
                    deaths=z["count"],
                    gear=end["items"],
                    essence=end["essence"],
                    foes=big,
                )
            )
        life = row["life"]
        changes = [q for q in row["transactions"] if q.get("kind") != "transfer"]
        trace.update(
            rooms=result,
            stages=[dict(k=q["key"], status=q["status"]) for q in verdict["stages"]],
            entry=row.get("entries", []),
            loss=life["loss"],
            healing=life["heal"],
            shield=life["shield"],
            cap_loss=life.get("capacity_debit", 0.0),
            changes=changes,
        )
        assert (
            abs(100 + trace["healing"] - trace["loss"] - trace["cap_loss"] - trace["hp"]) < 0.001
            or row["warnings"]
        )
        if trace["win"]:
            assert trace["full_replay"] and trace["eligible"]
    return records, scores


def generate(label, cohorts):
    path = LOG / "reviews" / label
    path.mkdir(exist_ok=False, parents=True)
    payload = []
    sources = [BASE / "travel_board.py", BASE / "travel_board.html", BASE / "proof.py"]
    for code in cohorts:
        items, source = interpret(code)
        payload.extend(items)
        sources.extend(
            [source, lockfile(items[0]["batch"]), batch(items[0]["batch"]) / "session.json"]
        )
    assert len({q["key"] for q in payload}) == len(payload)
    report = dict(as_of=now(), runs=payload, checks=manifest(sources))
    seal(path / "journeys.json", report)
    template = (BASE / "travel_board.html").read_text(encoding="utf8")
    content = typed(report).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    (path / "index.html").write_text(template.replace("__JOURNEYS__", content), encoding="utf8")
    print(
        label,
        len(payload),
        Counter(q["result"] for q in payload),
        sum(int(q["win"]) for q in payload),
    )


if __name__ == "__main__":
    generate(sys.argv[1], sys.argv[2:])
