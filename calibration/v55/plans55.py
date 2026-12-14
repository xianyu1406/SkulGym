from freeze55 import *


def design(keys, arms, need=1, limit=3800):
    rows = []
    for i, (z, name) in enumerate(keys):
        for arm in arms:
            rows.append(
                dict(seed=z, name="start-%02d" % i, expected=name, arm=arm, need=need, limit=limit)
            )
    return rows


def baseline(name):
    use = [(448377, "16(Clone)"), (336722, "17(Clone)"), (471710, "25(Clone)")]
    rows = design(use, ["near"])
    freeze(
        name,
        rows,
        dict(
            reason="Engineering first natural rooms, no scripted prefix. V54 seeds. 25 development,16/17 regression. Includes all outcomes."
        ),
    )
