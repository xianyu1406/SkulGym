"""Audit disjoint treatment allocations and observed enemy compositions."""

from basech import *
from protocol import rules


def inspect(target):
    gate = read(lockfile(target))
    refs = read(LOG / "baseline.json")
    spec = gate["plan"]
    assert gate["kind"] == "gate"
    priorseeds = {int(q["seed"]) for q in csvread(PREV / "results/episodes.csv")}
    priorcombat = set(priorseeds)
    priorseeds.update(prior())
    survey = {}
    for label in ("census", "census2"):
        for q in prior_trials(label):
            if q["status"] == "seen":
                survey[q["seed"]] = (label, q["map"])
    oldfoes = set()
    allocations = []
    usedgroups = set()
    for file in sorted(ORDER.glob("*.json")):
        plan = read(file)
        if plan["time"] >= gate["time"]:
            continue
        name = plan["name"]
        assert getdata(name)["finished"] <= gate["time"]
        if plan["kind"] == "survey":
            for q in runs(name):
                if q["status"] == "seen":
                    assert q["seed"] not in survey
                    survey[q["seed"]] = (name, q["map"])
            continue
        usedgroups.add(name)
        priorseeds.update(a["seed"] for a in plan["plan"])
        results = LOG / "results" / name / "rooms.csv"
        if results.exists():
            oldfoes.update(e["foes"] for e in csvread(results) if e.get("foes"))
    assert not {q["expected"] for q in spec if q["panel"] == "untrained"} & set(gate["prior"])
    unique = set()
    matrix = {}
    for x in spec:
        key = x["seed"]
        sub = x["panel"]
        mapname = x["expected"]
        source = None
        if sub not in ("historical", "loop"):
            assert key not in priorseeds
            source, layout = survey[key]
            assert layout == mapname
        pair = matrix.setdefault(key, dict(panel=sub, actors=[], map=mapname))
        assert pair["panel"] == sub and pair["map"] == mapname
        pair["actors"].append(x["arm"])
        if x["arm"] == "A":
            assert key not in unique
            unique.add(key)
            allocations.append(
                dict(
                    batch=target,
                    panel=sub,
                    seed=key,
                    room=mapname,
                    source=source or "old_regression",
                    seen=int(key in priorseeds),
                    used_for_development=int(mapname in gate["prior"]),
                    previous_handoff=int(mapname in gate["exposure"]["handoff"]),
                )
            )
    assert len(unique) == 50 and all(
        sorted(v["actors"]) == sorted(["A", gate["candidate"]]) for v in matrix.values()
    )
    assert sum(bool(x["source"] != "old_regression") for x in allocations) == 43
    d = LOG / "results" / target
    assignment = csvread(d / "episodes.csv")
    rooms = csvread(d / "rooms.csv")
    firsts = {int(x["id"]): x for x in rooms if int(x["level"]) == 1}
    rows = []
    for labels, group0 in group(assignment, "panel", "arm"):
        rosters = {firsts[int(v["id"])]["foes"] for v in group0 if int(v["id"]) in firsts}
        unseen = rosters - oldfoes
        new = [
            v for v in group0 if int(v["id"]) in firsts and firsts[int(v["id"])]["foes"] in unseen
        ]
        rows.append(
            labels
            | dict(
                assigned=len(group0),
                geom=len({v.get("start_signature") for v in group0 if v.get("start_signature")}),
                first_signature=len(set(q.get("roster") for q in group0 if q.get("roster"))),
                kinds=len(rosters),
                unseen_kinds=len(unseen),
                novel=len(new),
                novel_pass=sum(int(q["success"]) for q in new),
                other=len(group0) - len(new),
                other_pass=sum(int(q["success"]) for q in group0)
                - sum(int(q["success"]) for q in new),
            )
        )
    folder = LOG / "exposure" / target
    folder.mkdir(exist_ok=False, parents=True)
    csvout(folder / "allocation.csv", allocations)
    csvout(folder / "rosters.csv", rows)
    write(
        folder / "summary.json",
        dict(
            phase=target,
            previous=sorted(usedgroups),
            unique=len(unique),
            fresh=43,
            prior_fights=len(priorseeds),
            previous_compositions=len(oldfoes),
            reference=sha(lockfile(target)),
        ),
    )
    print(
        target, len(unique), "pairs. 43 novel seeds; no active development layout used in heldout."
    )


if __name__ == "__main__":
    for n in sys.argv[1:]:
        inspect(n)
