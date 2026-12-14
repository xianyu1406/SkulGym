"""Additional contact-age replication. Not part of the policy holdout."""

from probes import save


def edges():
    rows = []
    for seed in (134, 59):
        for cancel in (0, 3, 6, 9):
            for age in (12, 13, 14, 15):
                prefix = [2] * 51 + [0] * 10 + [1] * (20 if seed == 134 else 19) + [2]
                # Offset aims at cast #102. Only measured age at settlement is counted.
                keys = (
                    prefix + [0] * (102 - age - len(prefix)) + [6] + [0] * 6 + [cancel] + [0] * 38
                )
                rows.append(
                    dict(
                        name=f"edge{age}_{cancel}_{seed}",
                        keys=keys,
                        seed=seed,
                        scene="combat",
                        rep=1,
                        split="post_freeze_diagnostic",
                    )
                )
    return rows


if __name__ == "__main__":
    save("edges", edges())
