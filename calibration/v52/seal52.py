from common52 import *
from split52 import order
import random


def scheduled():
    rng = random.Random(52274)
    cases = read(CFG / "exam.json")
    result = []
    for rep in (1, 2, 3):
        block = []
        for case in cases:
            if case["name"] not in ("P10", "P17", "P21", "P23"):
                continue
            for lead in (0, 4, 8, 16):
                block.append(
                    case
                    | dict(
                        arm="near",
                        lead=lead,
                        keys=case["keys"][: len(case["keys"]) - lead],
                        rep=rep,
                        limit=720 + lead,
                    )
                )
        rng.shuffle(block)
        result += block
    return result


def freeze():
    protocol = read(OUT / "protocol.json")
    assert read(OUT / "exam-order.json") == order(read(CFG / "exam.json"), protocol["arms"])
    assert not (OUT / "exam-lock.json").exists() and not (OUT / "exam").exists()
    write(OUT / "timing-order.json", scheduled())
    files = [
        OUT / "protocol.json",
        OUT / "screen/session.json",
        OUT / "exam-order.json",
        OUT / "timing-order.json",
        OUT / "training/checkpoints.csv",
        OUT / "training/curve.jsonl",
        OUT / "teacher.npz",
        OUT / "training/plan.json",
        OUT / "snapshots.npz",
        OUT / "search.csv",
        OUT / "test-scores.csv",
        OUT / "test-rollouts.csv",
    ]
    for p, pat in (
        (ROOT / "calibration/v52", "*.py"),
        (ROOT / "src/skulgym/mob", "*.py"),
        (ROOT / "mob-native/src", "*.rs"),
        (OUT / "model", "*"),
        (CFG, "*.json"),
    ):
        files.extend(sorted(p.glob(pat)))
    files.extend(
        [
            ROOT / q
            for q in (
                "reports-v5/model/actor.npz",
                "reports-v5/model/agent.pt",
                "reports-v5.1/model/active.npz",
                "reports-v5.1.1/model/defence.npz",
                "src/skulgym/duel/signals.py",
                "calibration/v4live/bin/SkulGym.dll",
                "calibration/v4live/run_duel.py",
                "calibration/v4live/skulgym/client.py",
                "calibration/v41/online41.py",
            )
        ]
    )
    for stage in ("exam", "timing"):
        m = dict(
            phase=stage,
            time=now(),
            n=len(read(OUT / (stage + "-order.json"))),
            files={p.relative_to(ROOT).as_posix(): sha(p) for p in files},
        )
        write(OUT / (stage + "-lock.json"), m)
        verify(m["files"])
        print(stage, m["n"], len(m["files"]))


if __name__ == "__main__":
    freeze()
