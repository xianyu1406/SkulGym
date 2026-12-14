"""Preassignment, isolated evaluation and no-overwrite deployment."""

import random, datetime, shutil
from common41 import ROOT, CFG, OLD, OUT, read, sha, write

POLICIES = ["agent", "model", "ppo4", "guard"]


def now():
    return datetime.datetime.now().astimezone().isoformat()


def schedule():
    if (OUT / "order.json").exists():
        raise FileExistsError("already assigned")
    spec = dict(
        locked=now(),
        room="05(Clone)",
        mode="normal",
        duration=360,
        repeat=4,
        reps=2,
        policies=POLICIES,
        order_seed=726411,
        sim_seeds=[86731, 95291],
        near_far="after preparation by current distance, ID tie-breaker",
        contract="all assigned trials; zero loss, actual target death+settlement; B1 requires initial actor and instance",
        primary="clean, kills, low harm, initial counter, cost. No chain incentive in free-fight score.",
        pairing="condition + binding + repetition; summarize clustered by physical opening",
        cost="frames + 12*whiff + 2*dash requests + surplus attacks + actual dashes + 500*no kill + 500*not clean + 20*loss",
        timing="60 Hz. Prep damage or missing targets are invalid and retained. Unsolvable rows retained.",
        groups="free/turn/early/ready/double/cold/cold-late fixed at nominal physics, plus observed onset cohort",
    )
    rng = random.Random(spec["order_seed"])
    tickets = []
    for rep in range(spec["reps"]):
        block = [
            dict(
                name=q["name"],
                group=q["group"],
                binding=b,
                rep=rep + 1,
                seed=q["seed"],
                hash=q["hash"],
                policy=p,
            )
            for q in read(CFG / "blind.json")
            for b in ("near", "far")
            for p in POLICIES
        ]
        rng.shuffle(block)
        tickets += block
    write(CFG / "protocol.json", spec)
    write(OUT / "order.json", [x | dict(id=i) for i, x in enumerate(tickets)])


def verify():
    lock = read(OUT / "freeze.json")
    for name, value in lock["hashes"].items():
        if sha(ROOT / name) != value:
            raise RuntimeError("changed frozen dependency " + name)
    return lock


def seal():
    if (OUT / "freeze.json").exists() or (OUT / "live").exists():
        raise FileExistsError("already locked")
    selection = read(OUT / "selection.json")
    for key, value in read(OUT / "physics-lock.json")["hashes"].items():
        assert sha(ROOT / key) == value
    winner = selection["selected"]
    src = OUT / "train" / winner
    dest = OUT / "model"
    dest.mkdir()
    for n in ("actor.npz", "agent.pt", "settings.json", "summary.json"):
        shutil.copyfile(src / n, dest / n)
    files = [
        *dest.glob("*"),
        *CFG.glob("*.json"),
        OUT / "physics-lock.json",
        OUT / "order.json",
        OUT / "selection.json",
        OUT / "teacher/demos.npz",
        OUT / "teacher/search.json",
        OLD / "model/actor.npz",
        OLD / "ppo4/actor.npz",
        ROOT / "calibration/v4live/bin/SkulGym.dll",
        ROOT / "duel41-native/src/lib.rs",
        ROOT / "duel41-native/Cargo.lock",
        *list((ROOT / "src/skulgym/duel41").glob("*.py")),
        *list((ROOT / "calibration/v4live").glob("*.py")),
        *list((ROOT / "calibration/v4live/skulgym").glob("*.py")),
        *list((ROOT / "calibration/v41").glob("*.py")),
        *(ROOT / k for k in read(OLD / "freeze.json")["hashes"]),
    ]
    write(
        OUT / "freeze.json",
        dict(
            locked=now(),
            selected=winner,
            extra=read(dest / "settings.json")["extra"],
            actor=sha(dest / "actor.npz"),
            hashes={p.relative_to(ROOT).as_posix(): sha(p) for p in files},
        ),
    )
    print("locked", verify()["locked"], winner)


if __name__ == "__main__":
    import sys

    if "schedule" in sys.argv:
        schedule()
    else:
        seal()
