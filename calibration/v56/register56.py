"""Design by envelope and seed, never by success or future enemy order."""

from freeze56 import *


def cases(surveys=("census",)):
    groups = defaultdict(list)
    for name in surveys:
        for row in trials(name):
            groups[row["map"]].append(row["seed"])
    return groups


def select(groups, kinds, index):
    return [(groups[n + "(Clone)"][index], n + "(Clone)") for n in kinds]


def plan(items, arms, rng, rooms=1):
    rows = [
        dict(arm=arm, name="case-%03d" % i, seed=seed, expected=room, limit=3800, need=rooms)
        for i, (seed, room) in enumerate(items)
        for arm in arms
    ]
    random.Random(rng).shuffle(rows)
    return rows


def register(name, rows, goal, extra=()):
    baseline = dict(
        surface=True,
        controller="V55 Spatial, near. A unmodified, B travel, C remembered falls, D both. Health attribution is common.",
        rules="First natural control. Positive inventory or gold confirmation. Cleared empty wave, gate popup, key, map load and recovery. All assignments. 3800 ticks plus transition. Allow only Skul.",
        purpose=goal,
    )
    freeze(
        name,
        rows,
        baseline,
        [
            CFG / "protocol.json",
            ROOT / "calibration/v54/evidence54.py",
            ROOT / "calibration/v54/controls54.py",
            ROOT / "calibration/v55surface/Surface.cs",
            C55 / "profiles.json",
            *extra,
        ],
    )


def first():
    write(
        CFG / "protocol.json",
        dict(
            date=now(),
            version="5.6",
            dev=DEVELOP,
            regression=REGRESSION,
            holdout=SEARCH,
            design="First four-condition run. Freeze blind family allocation prior to control optimization. No training on blind data. Preserve technical trials and every scheduling record.",
        ),
    )
    register(
        "pilot",
        plan(select(cases(), DEVELOP, 0), "ABCD", 56419),
        "Development one complete 2x2 ablation on four independent seeds.",
        [OUT / "census/session.json"],
    )


if __name__ == "__main__":
    first()
