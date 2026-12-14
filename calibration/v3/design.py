"""Explicit open-loop protocols. Neither the simulator nor the estimator chooses inputs."""

import json
from pathlib import Path

from keys import combine


def trials():
    data = []

    def put(name, keys, group, scene="entry", split="fit", rep=1, seed=13791, tail=45, **extra):
        for r in range(rep):
            data.append(
                dict(
                    name=name,
                    group=group,
                    keys=keys + [0] * tail,
                    scene=scene,
                    split=split,
                    rep=r + 1,
                    seed=seed,
                    **extra,
                )
            )

    for k in range(2, 28):
        put(f"seek{k}", [2] * 46, "search", scene="combat", seed=k, tail=8, split="scout")
    for n in (16, 24, 30, 42):
        put(f"ent{n}", [2] * n + [9], "ground", scene="combat", rep=3)
    for n in (26, 37, 45, 51, 65):
        put(f"still{n}", [2] * n, "inbound", scene="combat", rep=2, tail=200)
    for a in (9, 12, 15):
        put(f"solo{a}", [a], "skill" if a >= 12 else "ground", rep=3, tail=385 if a == 12 else 54)
    put("double", [9] + [0] * 16 + [9], "chain", rep=3, tail=68)
    put("long_press", [9] * 88, "chain")
    for d in (1, 2):
        put(f"walk_hit{d}", [d] * 8 + [9 + d] + [d] * 52, "ground")
        put(f"back_hit{d}", [d] * 8 + [9 + (3 - d)] + [0] * 48, "ground")
        put(f"flight{d}", [d] * 4 + [d + 3] + [d] * 7 + [9 + d] + [d] * 44, "air", rep=2)
        put(
            f"air_skill{d}",
            [d] * 4 + [d + 3] + [d] * 7 + [12 + d] + [d] * 17 + [15] + [0] * 62,
            "skill",
        )
    for t in (5, 15, 23, 30, 35, 39):
        put(f"land{t}", [3] + [0] * (t - 1) + [9], "air")
    for t in (2, 5, 10, 16, 19, 20, 21, 22, 23, 26, 35, 49, 60):
        put(f"link{t}", [12] + [0] * (t - 1) + [15] + [0] * 45 + [12], "skill")
    for a, b, gaps in (
        (9, 9, range(2, 40)),
        (9, 3, range(2, 27)),
        (9, 6, range(2, 19)),
        (9, 12, range(2, 25)),
        (12, 9, (2, 6, 10, 14, 17, 19, 20, 21, 23)),
        (12, 6, (2, 6, 10, 15, 18, 22)),
        (6, 9, (2, 6, 10, 12, 14, 16, 18, 20, 22, 24)),
        (3, 9, (1, 3, 6, 14, 22, 25, 28, 36)),
    ):
        for gap in gaps:
            put(
                f"cancel{a}_{b}_{gap}",
                [a] + [0] * (gap - 1) + [b],
                "transition",
                prev=a,
                next=b,
                gap=gap,
            )
    for a, b in ((3, 9), (6, 9), (12, 9), (15, 12), (3, 6)):
        put(f"simul{a}_{b}", [combine(a, b)], "combined")
    for n in (14, 18, 20, 22, 23, 25, 27, 28, 31, 33, 36, 38, 43, 44, 47, 49):
        put(f"strike{n}", [2] * n + [9], "ground", scene="combat")
    for n in (24, 34, 41):
        for k in (1, 5, 12, 34):
            put(f"up{n}_{k}", [2] * n + [3] + [0] * (k - 1) + [9], "air", scene="combat", tail=55)
    for n in (24, 35, 44, 48):
        put(
            f"multi{n}",
            [2] * n + [9] + [0] * 15 + [9] + [0] * 14 + [9],
            "chain",
            scene="combat",
            tail=150,
        )
    for n in (0, 7, 15, 27, 40):
        put(f"throw{n}", [2] * n + [12] + [0] * 25 + [15], "skill", scene="combat", tail=98)
    return data


def held():
    rows = []

    def add(name, keys, group, scene="entry", tail=60):
        rows.append(
            dict(
                name=name,
                group=group,
                keys=keys + [0] * tail,
                scene=scene,
                split="holdout",
                seed=13791,
            )
        )

    add("stride", [2] * 13 + [9] + [2] * 51, "ground")
    add("left", [1] * 15 + [10] + [1] * 40, "ground")
    add("fall", [1] * 8 + [4] + [1] * 26 + [10] + [1] * 18, "air")
    add("air_left", [1] * 8 + [4] + [0] * 8 + [9], "air")
    add("held", [11] * 52, "ground")
    add("held_chain", [9] + [0] * 13 + [9] + [0] * 16 + [9], "chain")
    add("direction", [1] * 10 + [9] + [0] * 28 + [9], "chain")
    for i, (a, b, g) in enumerate(
        [
            (9, 6, 8),
            (9, 3, 15),
            (9, 12, 17),
            (12, 9, 12),
            (6, 9, 17),
            (12, 15, 18),
            (12, 15, 43),
            (12, 15, 75),
        ]
    ):
        add(
            f"handoff{i}", [2] * 3 + [a] + [0] * (g - 1) + [b], "transition" if b != 15 else "skill"
        )
    add("headless", [12] + [0] * 35 + [9] + [0] * 34 + [15], "skill")
    add("tele_back", [1] * 6 + [12] + [0] * 21 + [15] + [0] * 48 + [12], "skill")
    add("simul_left", [1] * 7 + [combine(4, 10)], "combined")
    for n in (12, 19, 26, 32, 39, 46, 52):
        add(f"contact{n}", [2] * n + [9], "ground", "combat")
    for n in (29, 40):
        for k in (3, 10):
            add(f"air{n}_{k}", [2] * n + [3] + [0] * (k - 1) + [9], "air", "combat")
    add("multi", [2] * 46 + [9] + [0] * 18 + [9], "chain", "combat")
    add("throw", [2] * 12 + [12] + [0] * 24 + [15], "skill", "combat")
    return rows


def save(name, rows):
    p = Path(__file__).with_name(name + ".json")
    p.write_text(json.dumps(rows, separators=(",", ":")), encoding="utf8")
    print(name, len(rows))


if __name__ == "__main__":
    save("fit", trials())
    save("held", held())
