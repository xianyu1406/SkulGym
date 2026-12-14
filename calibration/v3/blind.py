"""New designs. Run only after freezing the simulator and event protocol."""

from design import save
from keys import combine
from turn import turn


def plan():
    rows = []

    def add(name, group, seq, tail=66, seed=378231, phase=None):
        scene = "entry" if seed == 378231 else "combat"
        rows.append(
            dict(
                name=name,
                group=group,
                keys=seq + [0] * tail,
                split="blind",
                scene=scene,
                seed=seed,
                phase=phase,
            )
        )

    for d in (1, 2):
        for follow in (6, 9):
            add(f"tap{d}_{follow}", "turn", turn(d, 1, 7 if follow == 9 else 14, follow))
        add(f"turn{d}", "ground", [d] * 11 + [12 - d] + [d] * 43)
        add(f"air{d}", "air", [d] * 12 + [d + 3] + [d] * 11 + [9 + d] + [d] * 28)
    add("hold", "ground", [1] * 12 + [10] * 47)
    add("jump_late", "air", [2] * 4 + [3] + [0] * 37 + [9])
    add("link", "chain", [2] * 8 + [9] + [0] * 11 + [9] + [0] * 18 + [9])
    add("buffer", "chain", [1] * 4 + [9] + [0] * 6 + [9] + [0] * 13 + [9])
    for j, (a, b, gap) in enumerate(
        ((9, 6, 7), (9, 3, 11), (9, 12, 15), (6, 9, 5), (12, 9, 16), (12, 6, 21), (3, 9, 39))
    ):
        add(f"transition{j}", "transition", [1] * 5 + [a] + [0] * (gap - 1) + [b])
    for k in (4, 14, 31, 69, 112):
        add(f"recast{k}", "skill", [2] * 4 + [12] + [0] * (k - 1) + [15], tail=196)
    add("throw_air", "skill", [1] * 4 + [4] + [1] * 5 + [12] + [0] * 15 + [15])
    add(
        "throw_again",
        "skill",
        [1] * 4 + [12] + [0] * 10 + [15] + [0] * 35 + [12] + [0] * 148 + [15],
    )
    add("first_missing", "skill", [1] * 4 + [15] + [0] * 6 + [12])
    for i, (a, b) in enumerate(((5, 11), (7, 10), (8, 14), (10, 13))):
        add(f"combined{i}", "combined", [0] * 4 + [combine(a, b)])
    for n in (10, 13, 17, 21, 29, 34, 40, 45, 50, 55):
        add(f"ent{n}", "ground", [2] * n + [9], seed=13791)
    for n in (28, 39, 47):
        add(f"air_hit{n}", "air", [2] * n + [3] + [0] * 3 + [9], seed=13791)
    for n in (31, 41, 49):
        add(f"ent_chain{n}", "chain", [2] * n + [9] + [0] * 15 + [9], seed=13791)
    add("throw_at_ent", "skill", [2] * 17 + [12] + [0] * 19 + [15], seed=13791)
    for n in (44, 47, 53, 57, 60):
        add(f"approach{n}", "inbound", [2] * n, tail=168, seed=13791)
    for offset in (1, 5, 12, 13, 14, 15):
        add(
            f"melee_evasion{offset}",
            "dodge",
            [2] * 49 + [0] * (108 - offset - 49) + [6],
            seed=13791,
            phase=offset,
        )
    for lag in (1, 3, 6):
        add(f"hurt{lag}", "hurt", [2] * 50 + [0] * (107 + lag - 51) + [9], seed=13791)
    for n in (51, 61, 63, 68, 77):
        add(f"ranged{n}", "ranged", [2] * n, tail=110, seed=6)
    for f in (118, 120, 121, 122, 123, 124, 126):
        add(f"early{f}", "arrow_dodge", [2] * 52 + [0] * (f - 53) + [6], seed=6)
    for k in (3, 6):
        add(f"escape{k}", "arrow_chain", [2] * 55 + [0] * 63 + [6] + [0] * 5 + [k], seed=6)
    return rows


if __name__ == "__main__":
    save("blind", plan())
