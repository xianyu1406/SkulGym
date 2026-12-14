"""Corrected historical views. V5.5 stays intact; outcomes, attempts and budgets are inherited."""

from common56 import *
from statistics import median


def n(r, k):
    return float(r[k] or 0)


def amend(dest):
    old = csvread(V55 / "results/rooms.csv")
    delta = defaultdict(list)
    for r in csvread(dest / "adjustments.csv"):
        delta[r["phase"], r["id"], r["level"]].append(r)
    changes = []
    for v in old:
        corrections = delta[v["phase"], v["id"], v["level"]]
        over = sum(n(x, "overflow") for x in corrections)
        shield = sum(n(x, "shield") for x in corrections)
        down = n(v, "loss") + sum(n(x, "damage") - n(x, "original_loss") for x in corrections)
        up = n(v, "heal") + sum(n(x, "heal") - n(x, "original_heal") for x in corrections)
        assert abs(n(v, "start_hp") - down + up - n(v, "end_hp")) < 1e-6
        changes.append(
            {
                k: v[k]
                for k in "phase id level arm seed room success result start_hp end_hp exit_hp hp_per_assignment kills completion died stuck eligible received retained".split()
            }
            | dict(
                previous_loss=v["loss"],
                previous_heal=v["heal"],
                hp_loss=down,
                hp_heal=up,
                absorbed=shield,
                excess=over,
            )
        )
    csvout(dest / "amended-rooms.csv", changes)
    runs = csvread(dest / "runs.csv")
    results = []
    for r in runs:
        matched = [q for q in changes if (q["phase"], q["id"]) == (r["phase"], r["id"])]
        for x, y in [
            ("hp_loss", "damage"),
            ("hp_heal", "heal"),
            ("excess", "overflow"),
            ("absorbed", "shield"),
        ]:
            assert sum(q[x] for q in matched) == n(r, y)
        results.append(
            r
            | dict(
                success=next(
                    q["success"]
                    for q in csvread(V55 / "results/episodes.csv")
                    if q["phase"] == r["phase"] and q["id"] == r["id"]
                )
            )
        )
    csvout(dest / "amended-runs.csv", results)
    tab = []
    for k, rows in group(changes, "phase", "arm"):
        first = [v for v in rows if int(v["level"]) == 1]
        tab.append(
            k
            | dict(
                n=len(first),
                rooms=len(rows),
                first_exits=sum(int(v["success"]) for v in first),
                **{
                    col: sum(n(v, col) for v in rows)
                    for col in [
                        "previous_loss",
                        "previous_heal",
                        "hp_loss",
                        "hp_heal",
                        "absorbed",
                        "excess",
                        "died",
                        "stuck",
                        "kills",
                    ]
                },
            )
        )
    csvout(dest / "leaderboard.csv", tab)
    dash = csvread(dest / "dash-edges.csv")
    csvout(
        dest / "dash-summary.csv",
        [
            k
            | dict(
                requests=len(g),
                received=sum(int(q["received"]) for q in g),
                started=sum(int(q["started"]) for q in g),
                evasion=sum(int(q["evasion"]) for q in g),
                zero_cooldown=sum(float(q["cd"]) == 0 for q in g),
            )
            for k, g in group(dash, "lock", "ready")
        ],
    )
    print("corrected", len(results), len(changes), len(tab), "groups")


if __name__ == "__main__":
    amend(OUT / "history")
