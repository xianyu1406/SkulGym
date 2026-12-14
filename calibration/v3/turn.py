import json
from pathlib import Path


def turn(d, n, gap, follow):
    opposite = 3 - d
    a = (
        [0] * 4
        + [d] * 8
        + [3 + opposite]
        + [opposite] * (n - 1)
        + [0] * (gap - n)
        + [3]
        + [0] * 2
        + [follow]
    )
    return a + [0] * 32


if __name__ == "__main__":
    cases = [
        dict(
            name=f"turn_{d}_{n}_{gap}_{f}",
            keys=turn(d, n, gap, f),
            rep=r,
            split="turn_fit" if n != 2 else "turn_holdout",
        )
        for r in (1, 2)
        for d in (1, 2)
        for n, gap in ((1, 12), (2, 9), (4, 17))
        for f in (6, 9)
    ]
    Path(__file__).with_suffix(".json").write_text(json.dumps(cases))
