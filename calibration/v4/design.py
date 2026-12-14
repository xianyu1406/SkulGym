"""Legally reachable opening programs, in physical ticks. Distinct test seeds and prefixes."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports-v4"
CFG = ROOT / "configs/v4"


def opening(exam, name, n, seed, *, back=0, idle=4, slack=0):
    steps = [2 if n >= 0 else 1] * abs(n) + [1] * back
    if exam == "ready":
        # Stationary A starts on the first frame after walking. Fixed waits only.
        steps += [9] + [0] * (76 - slack)
    else:
        steps += [0] * idle
    return dict(name=name, exam=exam, keys=steps, seed=seed, scene="combat", rep=1)


def partitions():
    test = [
        opening("A", "A-far", -13, 387),
        opening("A", "A-mid", 5, 401, idle=7),
        opening("A", "A-turn", 18, 387, back=3, idle=5),
        opening("A", "A-edge", 24, 401, idle=6),
        opening("A", "A-close", 37, 387, idle=3),
        opening("A", "A-cross", 48, 401, idle=6),
        opening("ready", "B-ready1", 31, 387, slack=3),
        opening("ready", "B-ready2", 33, 401, slack=6),
        opening("ready", "B-ready3", 35, 387, slack=9),
        opening("ready", "B-ready4", 37, 401, slack=2),
        opening("fresh", "B-first1", 21, 401, idle=5),
        opening("fresh", "B-first2", 28, 387, idle=2),
        opening("fresh", "B-first3", 40, 401, idle=3),
        opening("fresh", "B-first4", 46, 387, idle=2),
    ]
    valid = [opening("A", f"va{n}", n, 223, idle=3) for n in (-8, 3, 15, 25, 36, 47)]
    valid.extend(
        opening("ready", f"vr{i}", n, 237, slack=g)
        for i, (n, g) in enumerate(((30, 2), (32, 4), (34, 7), (38, 10)))
    )
    valid.extend(opening("fresh", f"vf{n}", n, 223, idle=4) for n in (20, 27, 41, 45))
    return valid, test


def controls():
    valid, test = partitions()
    # No policy actions after a single opening strike or a pre-existing warning.
    rows = []
    for rep in (1, 2):
        for q in valid + test:
            if q["exam"] == "A":
                continue
            extra = [9] if q["exam"] == "fresh" else []
            rows.append(
                q
                | dict(
                    prefix=len(q["keys"]),
                    split="opportunity",
                    rep=rep,
                    keys=q["keys"] + extra + [0] * 110,
                )
            )
    return rows


def programs():
    return (
        [opening("A", f"walk{n}", n, 13791, idle=i) for n in range(-17, 56, 2) for i in (1, 8)]
        + [
            opening("fresh", f"face{n}", n, 13791, idle=i)
            for n in range(19, 54, 2)
            for i in (3, 10)
        ]
        + [
            opening("ready", f"threat{n}_{g}", n, 13791, slack=g)
            for n in range(27, 40)
            for g in range(1, 38, 2)
        ]
    )


def write(p, data):
    p.parent.mkdir(exist_ok=True, parents=True)
    p.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False),
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    valid, test = partitions()
    write(CFG / "controls.json", controls())
    write(
        CFG / "exams.json",
        dict(
            validation=valid,
            blind=test,
            replicas=3,
            order_seed=4096137,
            conditions="05(Clone), normal, chapter 1, Skul, no traits or items",
            duration=360,
            guard="all allocated rows retained, no retry or threat-based filtering",
            actions=[0, 1, 2, 9, 10, 11, 6, 7, 8],
            policies=["v1", "distance", "guard", "ppo", "no_dash", "no_cue"],
            tolerance=2,
            success="HP settlement by player + death callback, zero damage from any source including exchange",
            B="new warning after scored first hit then dash and observed evading zero-loss contact on that attack, then re-hit target and clean kill. Already-winding openings reported separately.",
            readiness="Use legal fixed prefix, no damage to player or death before start, ready group reports observed wind at start; missing/invalid opportunities count in denominator",
            conclusion="Require paired superior performance over active guard in actual threat conditions before any superiority claim.",
        ),
    )
