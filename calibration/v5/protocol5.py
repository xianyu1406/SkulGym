"""Immutable digital manifest for each evaluation round."""

import random, sys
from shared5 import OUT, CFG, C41, V41, ROOT, sha, write, read, manifest, validate, now, verify


def plan(stage):
    packs = ["first", "legacy"] if stage == "first" else ["final"]
    tickets = []
    rng = random.Random(651895 if stage == "first" else 175987)
    for rep in (1, 2):
        block = []
        for label in packs:
            previous = label == "legacy"
            policies = (
                ["frozen"]
                if previous
                else ["frozen", "guard"]
                if stage == "first"
                else ["frozen", "guard", "candidate"]
            )
            for c in read(CFG / (label + ".json")):
                for priority in ["slot0", "slot1"] if previous else ["near", "far"]:
                    for policy in policies:
                        block.append(
                            {k: c[k] for k in ("name", "seed", "hash", "group", "lead", "split")}
                            | dict(binding=priority, policy=policy, rep=rep, limit=720 + c["lead"])
                        )
        rng.shuffle(block)
        tickets.extend(block)
    return [t | dict(id=i) for i, t in enumerate(tickets)]


def seal(stage):
    assert stage in ("first", "final")
    if (OUT / f"{stage}-lock.json").exists() or (OUT / stage).exists():
        raise FileExistsError(stage)
    validate(read(V41 / "freeze.json")["hashes"])
    if stage == "final":
        verify("first")
    order = plan(stage)
    write(OUT / f"{stage}-order.json", order)
    files = [
        V41 / "model/actor.npz",
        V41 / "model/agent.pt",
        V41 / "freeze.json",
        OUT / f"{stage}-order.json",
        *CFG.glob("*.json"),
        *(ROOT / "calibration/v5").glob("*.py"),
        *(ROOT / "src/skulgym/twin").glob("*.py"),
        ROOT / "twin-native/src/lib.rs",
        ROOT / "twin-native/Cargo.lock",
        ROOT / "twin-native/Cargo.toml",
        ROOT / "calibration/v4live/bin/SkulGym.dll",
        *(
            ROOT / "calibration/v41" / q
            for q in ("online41.py", "common41.py", "grading.py", "partition.py")
        ),
        *(ROOT / "calibration/v4live").glob("*.py"),
        *(ROOT / "calibration/v4live/skulgym").glob("*.py"),
    ]
    if stage == "final":
        files.extend([*(OUT / "model").glob("*"), OUT / "selection.json"])
    write(
        OUT / f"{stage}-lock.json",
        dict(
            stage=stage,
            locked=now(),
            n=len(order),
            files=manifest(files),
            frozen=sha(V41 / "model/actor.npz"),
            candidate=sha(OUT / "model/actor.npz") if stage == "final" else None,
            sim_seeds=[561723, 873013] if stage == "first" else [447990, 839357],
            target="Two spawn-bound Ent IDs. Only after confirmed priority death does the rule select the survivor. History remapped. Not autonomous target selection.",
            deadline="4 ticks/decision. Stop at 720, death, both kills, unresolved death, 5 consecutive missing observations, or technical fault. Early intervention adds 16 to the deadline.",
            scoring="All allocated rows. Paired by opening, priority and repeat. Track live wave, interactive and activated gate, global enemy count separately. Actual HP loss including final frame.",
            cold="both bindings assigned by stable spawn slot, lead 0/16 share deadline. Never filter by post-policy contact or by kill.",
            recommended="Compare clean kills, total damage, speed, hit latency after switch, whiff and action excess. Same arena only.",
        ),
    )
    print(verify(stage)["locked"], len(order))


if __name__ == "__main__":
    seal(sys.argv[1])
