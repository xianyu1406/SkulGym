"""Natural contacts, without any calls to Contact.Measure."""

from design import save


def build():
    cases = []

    def put(name, group, keys, seed=13791, split="fit", tail=80, **kw):
        cases.append(
            dict(
                name=name,
                keys=keys + [0] * tail,
                group=group,
                scene="combat",
                seed=seed,
                split=split,
                **kw,
            )
        )

    for seed, stops in [
        (6, [54, 69, 83, 93, 103, 112, 120]),
        (7, [74, 85, 94, 105, 117, 126, 137]),
    ]:
        for n in stops:
            put(f"range{seed}_{n}", "ranged", [2] * n, seed, "scout", 260)
    for n in (43, 46, 48, 50, 52, 54, 56, 59, 62, 67):
        put(
            f"natural{n}",
            "inbound",
            [2] * n,
            split="holdout" if n in (46, 52, 59, 67) else "fit",
            tail=184,
        )
    for n, hit in [(45, 113), (51, 104)]:
        for phase in (1, 4, 8, 12, 13, 14, 15, 17, 21):
            start = hit - phase + 1
            # Face left before the dash in half the tests.
            keys = [2] * n + [0] * (start - n - 1) + [6]
            put(
                f"evade{n}_{phase}",
                "dodge",
                keys,
                split="fit" if n == 45 else "holdout",
                tail=45,
                phase=phase,
            )
        for lag in (1, 2, 3, 5, 8, 12, 16):
            for key in (9, 6):
                put(
                    f"hurt{n}_{key}_{lag}",
                    "hurt",
                    [2] * n + [0] * (hit + lag - 1 - n) + [key],
                    split="fit" if n == 45 else "holdout",
                    lag=lag,
                    follow=key,
                    tail=43,
                )
        for follow in (3, 6):
            for gap in (4, 8, 12):
                put(
                    f"break{n}_{follow}_{gap}",
                    "dodge",
                    [2] * n + [0] * (hit - n - 14) + [6] + [0] * (gap - 1) + [follow],
                    split="fit" if n == 45 else "holdout",
                    phase=14,
                    tail=40,
                )
    return cases


if __name__ == "__main__":
    save("natural", build())
