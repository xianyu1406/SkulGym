"""Independent ranged tests, longer timing and holdout sweeps."""

from design import save


def extra():
    a = []
    for n in (50, 53, 55, 57, 58, 60, 62, 64, 66, 70, 75, 79, 89, 95):
        a.append(
            dict(
                name=f"archer{n}",
                scene="combat",
                seed=6,
                group="ranged",
                split="fit" if n in (50, 55, 58, 62, 66, 75, 89) else "holdout",
                keys=[2] * n + [0] * 112,
            )
        )
    # Intercept a shot in flight, varying elapsed dash age, including late contacts.
    for n in (49, 54, 56):
        for at in range(111, 129, 2):
            a.append(
                dict(
                    name=f"bolt{n}_{at}",
                    scene="combat",
                    seed=6,
                    group="arrow_dodge",
                    split="fit" if n != 56 else "holdout",
                    keys=[2] * n + [0] * (at - n - 1) + [6] + [0] * 56,
                )
            )
    for phase in (12, 13, 14, 15):
        for key in (3, 6):
            at = 139 - phase
            a.append(
                dict(
                    name=f"bolt_chain{key}_{phase}",
                    scene="combat",
                    seed=6,
                    group="arrow_chain",
                    split="holdout",
                    keys=[2] * 54 + [0] * (at - 55) + [6] + [0] * 5 + [key] + [0] * 48,
                )
            )
    for n in (25, 30, 35):
        for rep in range(3):
            a.append(
                dict(
                    name=f"crit{n}",
                    rep=rep + 1,
                    scene="combat",
                    seed=13791,
                    group="crit",
                    split="fit",
                    keys=[2] * n + [9] + [0] * 17 + [9] + [0] * 14 + [9] + [0] * 53,
                )
            )
    for gap in (1, 3, 4, 6, 8, 12, 16, 19, 20, 22, 23, 28, 29, 30, 31):
        a.append(
            dict(
                name=f"third{gap}",
                scene="entry",
                group="chain3",
                split="fit",
                keys=[9] + [0] * 14 + [9] + [0] * (8 + gap) + [9] + [0] * 50,
            )
        )
    for k in (1, 3, 9, 12):
        a.append(
            dict(
                name=f"interrupt{k}",
                scene="entry",
                group="air",
                split="fit",
                keys=[3] + [0] * 6 + [9] + [0] * 5 + [k] + [0] * 65,
            )
        )
    return a


if __name__ == "__main__":
    save("extra", extra())
