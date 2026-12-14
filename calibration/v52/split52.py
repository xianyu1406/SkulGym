"""The real starting points and scoring contract are set before supervision."""

from common52 import *
from design52 import inspect
import random
from scene52 import scene
from collections import Counter


def order(test, arms):
    rng = random.Random(518039)
    result = []
    for rep in (1, 2, 3):
        block = [q | dict(arm=a, rep=rep) for q in test for a in arms]
        rng.shuffle(block)
        result += block
    return result


def split():
    if (OUT / "protocol.json").exists():
        raise RuntimeError("already assigned")
    m = read(OUT / "screen/session.json")
    check(m)
    inventory = read(OUT / "screen-order.json")
    held = [0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 12, 15, 17, 18, 21, 23, 25, 28]
    test = [inventory[i] for i in held]
    p = [inspect(m["trials"][i]) for i in held]
    clusters = {
        (
            q["seed"],
            round(q["x"] * 10),
            q["face"],
            q["cd"] // 3,
            tuple(
                (round(dx * 5), hp // 4, face, age // 4) for dx, hp, face, age in q["actors"][:3]
            ),
        )
        for q in p
    }
    assert len(clusters) == len(test) == len({tuple(q["keys"]) for q in test}) and all(
        q["status"] == "ready" for q in p
    )
    assert not set(tuple(q["keys"]) for q in test) & set(
        tuple(q["keys"]) for q in read(OUT / "dev-order.json")
    )
    write(CFG / "exam.json", test)
    arms = ["near", "nearest_live", "urgent", "all", "masked"]
    write(OUT / "exam-order.json", order(test, arms))
    write(
        OUT / "protocol.json",
        dict(
            time=now(),
            cases=held,
            arms=arms,
            hashes={
                k: sha(p)
                for k, p in [
                    ("config", CFG / "exam.json"),
                    ("order", OUT / "exam-order.json"),
                    ("screen", OUT / "screen/session.json"),
                ]
            },
            repeat=4,
            limit=720,
            reps=3,
            group="6 continuous, 12 pressure; same input and repetition paired. Every assigned trial counted; no retries.",
            eligibility="Three designated Ent spawn IDs still present, control available, grounded, no prior damage, unchanged room and spawn count.",
            success="All 3 designated deaths via positive player damage plus death callback and player alive. Zero cumulative loss to be clean. Room clear requires wave, zero enemies and open exit.",
            threat="While all three still alive at frame start. Track all three having wind/cast/contact/interruption, simultaneous wind, simultaneous directional coverage, contacts, external damage and 4+ overlap separately. Strict melee requires concurrent winds and present range coverage of all three; separate pre-start warnings.",
            selection="Fixed near. Highest full goal completions, then clean, lower total loss, worst loss, p95 and cost on independent validation. Retain every checkpoint. No training after exam.",
            diagnostics="Early handoff 0/4/8/16 on a fixed subset with 720+lead, all losses scored. Same-order, target and button searches after freeze. No official extra trials.",
        ),
    )
    print(len(test), len(order(test, arms)), Counter(q["group"] for q in test))


if __name__ == "__main__":
    split()
