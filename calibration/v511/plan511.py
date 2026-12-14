"""One timing audit and one untouched test. No live retries."""

import random, sys
from common511 import *


def program(phase):
    cases = []
    order = []
    if phase == "timing":
        for c in read(V51 / "pressure-programs.json"):
            for lead in (0, 4, 8, 16):
                keys = c["keys"][: len(c["keys"]) - lead]
                cases.append(
                    dict(
                        name=c["name"],
                        group=c["group"],
                        seed=c["seed"],
                        hash=keyhash(keys),
                        keys=keys,
                        lead=lead,
                        cohort="timing",
                    )
                )
    else:
        cases = read(CFG / "blind.json")
    rng = random.Random(763112 if phase == "timing" else 773232)
    for rep in (1, 2, 3):
        block = []
        for c in cases:
            if phase == "timing":
                arms = (
                    ("active", "key_gate", "hold_active", "nearest_live")
                    if c["lead"] in (0, 8)
                    else ("active",)
                )
            else:
                arms = ARMS + (("defence",) if (OUT / "model/defence.npz").exists() else ())
            for arm in arms:
                block.append(
                    {k: c[k] for k in ("name", "group", "seed", "hash", "cohort", "lead")}
                    | dict(rep=rep, arm=arm, policy=arm, limit=720 + c["lead"])
                )
        rng.shuffle(block)
        order += block
    return cases, [q | dict(id=i) for i, q in enumerate(order)]


def seal(phase):
    assert phase in ("timing", "exam")
    if (OUT / (phase + "-lock.json")).exists() or (OUT / phase).exists():
        raise FileExistsError(phase)
    old = previous()
    if phase == "exam":
        verify("timing")
    cases, order = program(phase)
    inputs = CFG / (phase + ".json")
    sequence = OUT / (phase + "-order.json")
    write(inputs, cases)
    write(sequence, order)
    files = [
        inputs,
        sequence,
        ROOT / "calibration/v511/live511.py",
        ROOT / "calibration/v511/control511.py",
        ROOT / "calibration/v511/common511.py",
        ROOT / "calibration/v511/plan511.py",
        V51 / "freeze.json",
        V51 / "pressure-programs.json",
        V51 / "pressure-lock.json",
    ]
    if phase == "exam":
        files.extend(
            [
                *list((ROOT / "calibration/v511").glob("*.py")),
                *list((OUT / "model").glob("*")),
                *list(CFG.glob("*.json")),
                OUT / "decision.json",
            ]
        )
    spec = dict(
        locked=now(),
        phase=phase,
        files=old["files"] | manifest(files),
        selectors=old["selectors"],
        n=len(order),
        seeds=read(V51 / "pressure-lock.json")["sim_seeds"]
        if phase == "timing"
        else [541972, 647887, 359572],
        contract="V5.1 unchanged. Preserve invalid starts. Both deaths confirmed, zero all-source loss through final settlement. 720 ticks at original timing plus entire intervening lead. No online search, restarts or training.",
        comparison="All allocated and valid. Paired by full prefix and repetition; cluster by world program. Prioritize dual kills, clean, loss, worst, P95, whiff, dash and switch burden.",
        budget="One optimization round. Only fit a defensive correction if robust earlier or low-level alternatives are demonstrated. Keep both high and low frozen for the switch contrast.",
    )
    write(OUT / (phase + "-lock.json"), spec)
    print(phase, verify(phase)["locked"], len(order))


if __name__ == "__main__":
    seal(sys.argv[1])
