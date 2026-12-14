"""A separate mechanistic follow-up. Neither a retake nor part of main estimates."""

from common53 import *
from plan53 import point, order
from schedule53 import case


def define():
    if (OUT / "coastscreen-order.json").exists():
        raise FileExistsError
    data = []
    for j, (d, n, steps) in enumerate(
        [
            (1, 5, 4),
            (1, 10, 5),
            (1, 14, 6),
            (1, 16, 3),
            (2, 44, 10),
            (2, 46, 8),
            (2, 50, 6),
            (2, 52, 4),
            (1, 21, 3),
            (1, 26, 5),
            (2, 43, 14),
            (2, 53, 9),
        ]
    ):
        data.append(
            case(f"R{j:02}", 17, [0] * steps + [d] * n, "opening" if d == 1 else "approach")
        )
    write(OUT / "coastscreen-order.json", data)
    write(
        OUT / "coast-protocol.json",
        dict(
            time=now(),
            purpose="Exploratory after main. Check the same frozen networks with an additional one-window attack veto only in visible Dash and a 1–5 frame warning.",
            condition="First four independently eligible and nonoverlapping clusters from each ordered family. No scoring in screening. Keep all repeats. Compare rule vs rule_hold and neural vs neural_hold.",
            n=8,
            reps=3,
            hash=sha(OUT / "coastscreen-order.json"),
            main=sha(OUT / "exam/session.json"),
        ),
    )


def choose():
    m = read(OUT / "coastscreen/session.json")
    check(m)
    used = {t["hash"] for t in read(OUT / "screen-order.json")}
    prior = {row["cluster"] for row in csvread(OUT / "clusters.csv")}
    for phase in ["screen", "dev"]:
        for t in read(V52 / phase / "session.json")["trials"]:
            used.add(digest(t["keys"]))
            if t["status"] in ("ready", "clean", "damaged"):
                prior.add(str(point(V52 / phase / t["file"])))
    counts = Counter()
    cs = []
    for t, ref in zip(m["trials"], read(OUT / "coastscreen-order.json"), strict=True):
        state = str(point(OUT / "coastscreen" / t["file"]))
        if (
            t["status"] == "ready"
            and state not in prior
            and t["hash"] not in used
            and counts[t["group"]] < 4
        ):
            cs.append(ref)
            counts[t["group"]] += 1
            prior.add(state)
            used.add(t["hash"])
    return order(cs, ["rule", "rule_hold", "neural", "neural_hold"], 539121), cs


def freeze():
    assert not (OUT / "coast-lock.json").exists()
    plan, cs = choose()
    print([x["name"] for x in cs], flush=True)
    assert len(plan) == 96
    write(OUT / "coast-order.json", plan)
    files = read(OUT / "exam-lock.json")["files"].copy()
    for f in [
        *sorted((ROOT / "calibration/v53").glob("*coast*.py")),
        OUT / "exam/session.json",
        OUT / "coastscreen/session.json",
        OUT / "coast-order.json",
        OUT / "coast-protocol.json",
    ]:
        files[f.relative_to(ROOT).as_posix()] = sha(f)
    write(OUT / "coast-lock.json", dict(time=now(), n=len(plan), files=files))


if __name__ == "__main__":
    (define if sys.argv[1] == "define" else freeze)()
