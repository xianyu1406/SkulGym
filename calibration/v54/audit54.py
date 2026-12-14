"""Independent provenance checks for variable initial states and exit transitions."""

from common54 import *
from freeze54 import signature


def verify_exit(t, phase):
    trip = t.get("goal_tick")
    steps = 0
    last_zero = None
    raw_zero = None
    proof = []
    for q in stream(OUT / phase / t["file"]):
        if q["kind"] != "frame":
            continue
        steps += 1
        s = q["state"]
        if not trip or steps < trip:
            continue
        if s["cleared"] and not s["enemyCount"]:
            last_zero = steps
            if raw_zero is None:
                raw_zero = steps
        if last_zero and (
            not s["cleared"]
            or any(a["kind"] != "Unspecified" or a["hp"] < 2999 for a in entities(s))
        ):
            last_zero = None
        if steps == t.get("interaction"):
            assert last_zero and last_zero <= steps
            assert s["cleared"] and all(
                a["kind"] == "Unspecified" and a["hp"] >= 2999 for a in entities(s)
            )
            proof.append(steps)
            break
    if t["exit_confirmed"]:
        assert proof and t["interaction"] < t["room_frame"] < t["recovered"]
        assert t["command_observed"]
    return dict(
        phase=phase,
        id=t["id"],
        map=t["room"],
        triple=trip,
        first_zero_after=raw_zero,
        latest_unbroken_zero=last_zero,
        claims=t.get("claims"),
        pulse=t.get("interaction"),
        entered=t.get("room_frame"),
        restored=t.get("recovered"),
        confirmed=t["exit_confirmed"],
    )


def audit(out):
    cases = []
    counts = []
    proofs = []
    for phase in read(OUT / "panels.json"):
        for t in refphase(phase):
            if phase in ("E", "R"):
                proofs.append(verify_exit(t, phase))
            folder = OUT / phase
            sign = signature(t, folder)
            with gzip.open(folder / t["file"]) as file:
                rec = Counter(
                    row[9 : row.index(b'"', 9)].decode()
                    for row in file
                    if row.startswith(b'{"kind":"')
                )
            assert rec["frame"] + rec["arrival"] == t["frames"]
            assert rec["decision"] == (t["frames"] + 3) // 4
            cases.append(
                dict(
                    phase=phase,
                    id=t["id"],
                    name=t["name"],
                    arm=t["arm"],
                    rep=t["rep"],
                    cluster=digest(sign.encode()),
                    prefix=digest(t["keys"]),
                    decisions=rec["decision"],
                    frames=rec["frame"],
                    transition=rec["arrival"],
                )
            )
    for label, part in group(cases, "phase"):
        pairs = sum(len({q["cluster"] for q in g}) == 1 for k, g in group(part, "name", "rep"))
        counts.append(
            label
            | dict(
                assigned=len(part),
                prefixes=len({q["prefix"] for q in part}),
                names=len({q["name"] for q in part}),
                clusters=len({q["cluster"] for q in part}),
                all_arms_same_cluster=pairs,
                groups=len({(q["name"], q["rep"]) for q in part}),
                **{k: sum(q[k] for q in part) for k in ("decisions", "frames", "transition")},
            )
        )
    print(
        "frames incl. transition",
        sum(t["frames"] + t["transition"] for t in counts),
        "decisions",
        sum(t["decisions"] for t in counts),
    )
    signatures = {(r["phase"], str(r["id"])): r["cluster"] for r in cases}
    aligned = []
    for label, records in group(csvread(out / "paired.csv"), "phase", "a", "b"):
        keep = [
            r
            for r in records
            if signatures[r["phase"], r["left"]] == signatures[r["phase"], r["right"]]
        ]
        delta = {
            col: sum(float(r[col] or 0) for r in keep)
            for col in ("win", "clean", "a_loss", "b_loss", "after_kills", "after_loss")
        }
        aligned.append(
            label
            | dict(
                scheduled=len(records),
                matched=len(keep),
                starts=len({r["name"] for r in keep}),
                **delta,
            )
        )
    for file, data in (
        ("aligned-starts", aligned),
        ("observation-starts", cases),
        ("sample-counts", counts),
        ("wave-checks", proofs),
    ):
        csvout(out / (file + ".csv"), data)


if __name__ == "__main__":
    audit(OUT / "results")
