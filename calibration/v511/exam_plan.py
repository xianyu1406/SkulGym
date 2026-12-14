"""Examination is disjoint from the timing repetitions and the two diagnostic branches."""

import random, sys
from common511 import *


def schedule():
    items = read(CFG / "blind.json")
    arms = (*ARMS, "target_ft", "defence")
    rng = random.Random(773232)
    order = []
    for rep in (1, 2, 3):
        stage = []
        for c in items:
            for name in arms:
                stage.append(
                    {k: c[k] for k in ("name", "hash", "group", "seed", "lead", "cohort")}
                    | dict(
                        rep=rep,
                        arm=name,
                        policy="active" if name == "target_ft" else name,
                        limit=720,
                    )
                )
        rng.shuffle(stage)
        order += stage
    return items, [r | dict(id=i) for i, r in enumerate(order)]


def seal():
    verify("timing")
    path = OUT / "exam-lock.json"
    if path.exists() or (OUT / "exam").exists():
        raise FileExistsError("already opened")
    q, order = schedule()
    write(CFG / "exam.json", q)
    write(OUT / "exam-order.json", order)
    assert len(q) == 24 and len(order) == 576 and len(set(c["hash"] for c in q)) == 24
    candidate = read(OUT / "model/selection.json")
    files = [
        *(ROOT / "calibration/v511").glob("*.py"),
        *CFG.glob("*.json"),
        *(OUT / "model").glob("*"),
        OUT / "timing-lock.json",
        OUT / "exam-order.json",
        OUT / "decision.json",
        OUT / "teacher/stats.json",
        OUT / "teacher/demonstrations.npz",
        OUT / "teacher/edits.json",
        OUT / "training/priority.npz",
    ]
    base = verify("timing")
    spec = dict(
        phase="exam",
        locked=now(),
        files=base["files"] | manifest(files),
        selectors=base["selectors"],
        n=len(order),
        models={q["mode"]: sha(OUT / "model" / (q["mode"] + ".npz")) for q in candidate["trained"]},
        seeds=[673420, 780513, 983422],
        arms=list(dict.fromkeys(q["arm"] for q in order)),
        origin="Key gate and same-weights hold use the unchanged V5.1 active model. Opening uses independently trained weights. High-only and lower movement-only candidates each differ from active in one component.",
        indicators="Primary new pressure, n=12 physical prefixes x 3 reps per arm. Continuous and survivor-wind strata each 6 x 3. All assigned reported. Shared pair = identical prefix and repetition with both starts valid, no retrospective sorting.",
        outcome="Original V5.1 deaths, forced retarget, whole-episode positive loss, simultaneous exchange, 720 frames, original protocol for missing bindings.",
        decision="For V5.2 compare complete-kill coverage, valid clean safety and per-program paired losses before cumulative and worst loss, P95, whiffs and dash costs. Prefer an established simple controller unless switching has clear replicated safety or efficiency advantage. No additional optimization rounds.",
    )
    write(path, spec)
    print(verify("exam")["locked"], len(order))


if __name__ == "__main__":
    seal()
