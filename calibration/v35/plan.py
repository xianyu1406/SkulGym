"""Pure input programs, fixed before collecting any scored rollout."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "reports-v3.5"
CFG = ROOT / "configs/v3.5"


def prep(net, reverse=0):
    if reverse:
        return [2] * (net + reverse) + [1] * reverse + [0] * 4
    return [1 if net < 0 else 2] * abs(net) + [0] * 4


def make(net, reverse=0):
    return dict(
        name=f"{'turn' if reverse else 'offset'}{net:+03d}",
        net=net,
        reverse=reverse,
        keys=prep(net, reverse),
    )


DEVELOP = [
    make(n) for n in (-18, -11, -5, 0, 6, 12, 16, 22, 26, 30, 34, 38, 42, 46, 51, 54, 56, 59, 62)
] + [make(19, 2)]
HELD = [make(n) for n in (-15, -3, 9, 23, 35, 50, 53, 61)] + [make(14, 3)]
VALID = [make(n) for n in (-12, -1, 7, 18, 27, 33, 40, 47, 52)] + [make(21, 2)]

if __name__ == "__main__":
    # No learned policy is ever called during preparation checks.
    protocol = dict(
        map="05(Clone)",
        seed=13791,
        repeat=4,
        limit=96,
        replicas=5,
        scene="normal / chapter 1 / combat / Skul / no equipment / no traits",
        actions=[0, 1, 2, 9, 10, 11],
        development=DEVELOP,
        validation=VALID,
        holdout=HELD,
        target="nearest living Ent by Euclidean transform distance at end of preparation. Lock ID for episode.",
        outcome="first actual ground BasicAttack HP decrease to locked ID before player damage. Simultaneous trade fails. Isolated wrong-target hit ends. Player hit from ANY source counts.",
        baselines=["uniform", "fixed", "rule", "ppo"],
        order_seed=35117,
        criteria=dict(live_min=0.8, absolute_gap_max=0.1),
        scope="one room only",
    )
    CFG.mkdir(parents=True, exist_ok=True)
    (CFG / "protocol.json").write_text(
        json.dumps(protocol, indent=2), encoding="utf8", newline="\n"
    )
    cases = [
        dict(
            name=q["name"],
            keys=q["keys"],
            group="prepare",
            scene="combat",
            rep=r,
            seed=13791,
            split="development",
        )
        for r in (1, 2)
        for q in DEVELOP
    ]
    (CFG / "prepare.json").write_text(json.dumps(cases), encoding="utf8")
