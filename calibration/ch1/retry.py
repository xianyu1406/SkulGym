"""Form a new *development-only* batch over previously scored attempts."""

from protocol import *


def choose(name, phase, numbers, arms, salt):
    parent = runs(phase)
    indexes = [int(v) for v in numbers.split(",")]
    assert len(set(indexes)) == len(indexes)
    rng = random.Random(int(salt))
    rows = []
    for j, i in enumerate(indexes):
        p = parent[i]
        for a in arms.split(","):
            rows.append(
                dict(
                    arm=a,
                    seed=p["seed"],
                    expected=p["expected"],
                    limit=3800,
                    need=p["need"],
                    panel="correction",
                    name=f"correction-{j}",
                )
            )
    rng.shuffle(rows)
    freeze(
        name,
        rows,
        "tune",
        "只复测已经归入开发的起点。保持原先一房或两房预算，验证高墙绕路、接连弹跳与未知表面的重规划，保留不利结果。",
        rng,
        seed=int(salt),
        previous=phase,
        origins=indexes,
    )


if __name__ == "__main__":
    choose(*sys.argv[1:])
