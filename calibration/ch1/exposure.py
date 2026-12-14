"""Forensic search for control-only exposure to a proposed evaluation layout.
Never imported by a controller. No training labels are read from future data.
"""

from basech import *


def verify_handoffs(target):
    gate = read(lockfile(target))
    families = set(q["expected"] for q in gate["plan"] if q["panel"] == "untrained")
    exposures = []
    for f in sorted(ORDER.glob("*.json")):
        w = read(f)
        n = w["name"]
        if w["time"] >= gate["time"] or w["kind"] == "survey":
            continue
        for row in runs(n):
            if row.get("map") in families:
                raise ValueError(("active layout", n, row["id"]))
            for spot in row.get("loads", []):
                if spot["map"] not in families:
                    continue
                if spot["level"] < row["need"]:
                    raise ValueError(("second room", n, row["id"]))
                since = spot["t"]
                damage = loss = inputs = 0
                index = 0
                active = Counter()
                for event in stream(batch(n) / row["file"]):
                    if event["kind"] == "decision" and event["t"] >= since:
                        active[event["task"]] += 1
                    if event["kind"] != "frame":
                        continue
                    index += 1
                    if index <= since:
                        continue
                    damage += event["dealt"]
                    loss += event["loss"]
                    inputs += event["key"] != 0
                exposures.append(
                    dict(
                        phase=n,
                        id=row["id"],
                        room=spot["map"],
                        level=spot["level"],
                        duration=row["frames"] - since,
                        nonneutral=inputs,
                        dealt=damage,
                        loss=loss,
                        tasks=typed(dict(active)),
                    )
                )
                assert set(active) <= {"control_probe"} and damage == 0, exposures[-1]
    folder = LOG / "exposure"
    folder.mkdir(exist_ok=True)
    out = folder / (target + ".json")
    result = dict(
        families=sorted(families),
        probe_only=exposures,
        controls=dict(Counter(r["room"] for r in exposures)),
    )
    if not out.exists():
        seal(out, result)
    else:
        assert read(out) == result
    print(
        target,
        sorted(families),
        "hand-off only",
        result["controls"],
        sum(q["duration"] for q in exposures),
        "physical frames",
    )


if __name__ == "__main__":
    verify_handoffs(sys.argv[1])
