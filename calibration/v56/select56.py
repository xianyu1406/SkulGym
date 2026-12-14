"""Locked lexicographic selection. Evaluators cannot read staged tests."""

from common56 import *
from allocation56 import design, plan, register, MAIN, SURVEYS
from score56 import build


def score(rows):
    duration = sum(int(r["frames"]) if int(r["success"]) else 3800 for r in rows)
    return (
        sum(int(r["success"]) for r in rows),
        -sum(int(r["death"]) for r in rows),
        -sum(int(r["stall"]) for r in rows),
        sum(float(r["weighted"]) for r in rows),
        -sum(float(r["repeat_hp"]) for r in rows),
        -duration,
    )


def selection(rows):
    assert len(rows) == 32 and {q["phase"] for q in rows} == {"dev"}
    scores = {}
    common = None
    for arm in "ABCD":
        armrows = [q for q in rows if q["arm"] == arm]
        seeds = {int(q["seed"]) for q in armrows}
        assert len(armrows) == len(seeds) == 8
        if common is not None:
            assert common == seeds
        common = seeds
        scores[arm] = list(score(armrows))
    chosen = max("BCD", key=lambda x: scores[x])
    return dict(
        candidate=chosen,
        ranks=scores,
        eligible="BCD; ties resolved in that order",
        panels=["dev"],
        tie_time="Non-completions charged full room budget",
    )


def assignments(clusters, winner):
    return {
        name: plan(clusters[name], ["A", winner], 560820 + i, 2 if name == "chain" else 1)
        for i, name in enumerate(MAIN)
    }


def seal():
    if (CFG / "winner.json").exists():
        raise FileExistsError("sealed selection")
    dev = OUT / "development"
    tabs = build(dev, ["pilot", "dev"])
    choice = selection([t for t in tabs["episodes"] if t["phase"] == "dev"])
    write(CFG / "winner.json", choice)
    groups = read(CFG / "cohorts.json")
    assert design() == {k: list(map(tuple, v)) for k, v in groups.items()}
    print(choice, flush=True)
    notes = dict(
        score=read(CFG / "selection.json"),
        choice=choice,
        stop="Run every assignment once. Count errors. Do not reselect. In a two-room attempt both exits, third response, resource continuity and second positive combat are required.",
        endpoint="First compare full-denominator exits, death and stall counts. Conditional and zero-filled HP, actual HP, healing, shields and excess are separate.",
    )
    for name, rows in assignments(groups, choice["candidate"]).items():
        register(
            name,
            rows,
            notes | dict(cohort=name),
            [
                PKG / "select56.py",
                PKG / "allocation56.py",
                PKG / "score56.py",
                dev / "episodes.csv",
                dev / "overall.csv",
                OUT / "dev/session.json",
                *(OUT / p / "session.json" for p in SURVEYS),
            ],
        )


if __name__ == "__main__":
    seal()
