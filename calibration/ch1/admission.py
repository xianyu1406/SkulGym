"""One-way exposure bookkeeping. Never used by the deployed policy."""

from basech import *


def exposure():
    # Differentiate earlier control restoration, attempted ordinary combat, and
    # load-only surveys. At least 5 unused natural seeds, in committed order.
    earlier = set()
    previous = set()
    in_this = set()
    loaded = set()
    paired = set()
    for ph in read(V55 / "panels.json"):
        for q in old_trials(ph):
            if q.get("map"):
                previous.add(q["map"])
            previous.update(v["map"] for v in q.get("loads", [])[: max(q.get("need", 1) - 1, 0)])
    for r in csvread(PREV / "results/rooms.csv"):
        previous.add(r["room"])
    for r in csvread(PREV / "results/transfer.csv"):
        earlier.add(r["destination"])
    # Earlier attempts can be imperfect evidence, never use no appearance in a
    # limited sample as a claim that a layout has never been seen.
    for m in sorted(ROOT.glob("reports-v*/**/session.json")):
        if m.is_relative_to(PREV) or m.is_relative_to(V55):
            continue
        rows = read(m)
        if isinstance(rows, dict):
            for q in rows.get("trials", []):
                if isinstance(q, dict) and q.get("map"):
                    earlier.add(q["map"])
    for m in (LOG / "runs").glob("*/session.json"):
        s = read(m)
        lock = read(lockfile(s["phase"]))
        if lock["kind"] == "survey":
            continue
        for v in s["trials"]:
            if v.get("map"):
                in_this.add(v["map"])
            if v.get("need", 1) > 1:
                in_this.update(k["map"] for k in v.get("loads", [])[: v["need"] - 1])
            loaded.update(r["map"] for r in v.get("loads", []))
            if lock["kind"] == "gate" and v.get("panel") == "untrained":
                paired.add(v["expected"])
    return dict(
        earlier=sorted(earlier),
        previous=sorted(previous),
        development=sorted(in_this),
        handoff=sorted(loaded - in_this),
        used_holdout=sorted(paired),
    )


def eligible(pool):
    # Never sort by inferred difficulty or observed performance.
    book = exposure()
    names = list(
        dict.fromkeys([k for names in HOLDOUT for k in names] + [f"{i:02d}" for i in range(35)])
    )
    excluded = set(book["development"]) | set(book["used_holdout"])
    allow = [k for k in names if k + "(Clone)" not in excluded and len(pool[k]) >= 5]
    strict = [k for k in allow if k + "(Clone)" not in book["handoff"]]
    ranked = strict + [k for k in allow if k not in strict]
    if len(ranked) < 3:
        raise ValueError("insufficient segregated layouts")
    return ranked[:3], book
