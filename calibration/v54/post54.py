"""Separate, exploratory verification for time-budgeted pursuit and room completion."""

from common54 import *
from freeze54 import freeze, signature, order
from screen54 import task


def setup():
    rows = []
    for d, n, t in [
        (2, 8, 43),
        (1, 9, 24),
        (2, 17, 42),
        (1, 17, 39),
        (1, 27, 36),
        (2, 26, 24),
        (2, 24, 42),
        (1, 10, 61),
    ]:
        rows.append(task(17, f"X{len(rows):02}", [d] * n + [0] * t, "ledge-budget", "B"))
    for k, z in [(17, 55), (31, 44), (68, 11), (79, 10), (93, 4)]:
        rows.append(task(6, f"X{len(rows):02}", [0] * z + [2] * k, "mixed-control", "B", "mixed"))
    write(OUT / "screenX-order.json", rows)
    write(
        OUT / "X-plan.json",
        dict(
            time=now(),
            purpose="Follow-up only. Keep weights fixed; account for unsaturated opportunity cost of an OPTIONAL target, leaving the objective intact.",
            budget="6 new cliff and 3 mixed intentional negative controls, first legal unseen cluster in listed priority, 2 repetitions, two arms.",
            hash=sha(OUT / "screenX-order.json"),
        ),
    )
    write(
        OUT / "dev4-order.json",
        [
            task(z, "mount" + str(j), [2] * n, "escape-dev", "E", "all_three", "room", 3800)
            for j, (z, n) in enumerate(((448377, 21), (336722, 19), (471710, 17)))
        ],
    )


def assignments():
    old = set(x["cluster"] for x in csvread(OUT / "eligibility.csv"))
    taken = {v["hash"] for v in read(OUT / "screen-order.json")}
    for version, phases in ((V53, ["screen", "coastscreen"]), (V52, ["screen", "dev"])):
        for ph in phases:
            for v in read(version / (ph + "/session.json"))["trials"]:
                old.add(signature(v, version / ph))
                taken.add(digest(v["keys"]))
    count = Counter()
    subset = []
    for q, r in zip(refphase("screenX"), read(OUT / "screenX-order.json"), strict=True):
        k = signature(q, OUT / "screenX")
        if (
            k not in old
            and q["hash"] not in taken
            and q["status"] == "ready"
            and count[q["seed"]] < (6 if q["seed"] == 17 else 3)
        ):
            subset.append(r)
            old.add(k)
            count[q["seed"]] += 1
    assert len(subset) == 9, count
    return order(subset, ["tuned", "budget"], 2, 541022)


def freeze_extra():
    files = [ROOT / q for q in read(OUT / "B-lock.json")["files"]] + [
        OUT / "X-plan.json",
        OUT / "screenX/session.json",
        *[
            ROOT / "calibration/v54" / (n + ".py")
            for n in ("post54", "adjust54", "encounter_extra54", "capture_extra54")
        ],
    ]
    freeze(
        "X",
        assignments(),
        files,
        "Post-discovery new prefixes, fixed weights against maximum time for non-objective target; all 720 ticks counted. Entire panel reported separately.",
    )


if __name__ == "__main__":
    (setup if sys.argv[1] == "setup" else freeze_extra)()
