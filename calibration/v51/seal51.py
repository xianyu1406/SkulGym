"""One-way selection by development results; preassign every physical start to every strategy."""

from common51 import (
    ROOT,
    CFG,
    OUT,
    OLD,
    read,
    write,
    sha,
    manifest,
    validate,
    verify_low,
    now,
    verify,
    keyhash,
    POLICIES,
    csvout,
)
import shutil, json, random


def select():
    from learn51 import SEEDS
    from batch51 import rank
    from policy51 import HYSTERESIS

    results = []
    for seed in SEEDS:
        for mode in ("opening", "free", "hysteresis"):
            f = OUT / "train" / f"{mode}-{seed}"
            summary = read(f / "summary.json")
            results.append(dict(name=f.name, **summary))
    best = {
        m: max(
            [x for x in results if (x["mode"] == "opening") == opening],
            key=lambda x: rank(x["validation"]),
        )
        for m, opening in (("active", False), ("opening", True))
    }
    baselines = read(OUT / "train/baselines.json")
    dynamic = max(("nearest_live", "low_hp", "warning"), key=lambda key: rank(baselines[key]))
    return dict(
        selected=best,
        all=results,
        strongest_dynamic=dynamic,
        margin=HYSTERESIS if best["active"]["mode"] == "hysteresis" else 0.0,
        validation=baselines,
        criterion="kills, clean, low loss, low worst, low P95, low cost; earlier checkpoint breaks exact ties",
    )


def schedule():
    original = read(CFG / "blind.json")
    extra = []
    for q in original:
        if q["group"] in ("cooldown", "late"):
            keys = q["keys"][:-16]
            extra.append(q | dict(keys=keys, hash=keyhash(keys)))
    assert not (
        {q["hash"] for q in extra}
        & {q["hash"] for kind in ("train", "val", "blind") for q in read(CFG / (kind + ".json"))}
    )
    order = []
    rng = random.Random(284773)
    for r in (1, 2, 3):
        block = []
        for name, pool, policies in (
            ("blind", original, POLICIES),
            ("idle", original, ["idle"]),
            ("lead", extra, ["active", "near"]),
        ):
            for q in pool:
                for p in policies:
                    block.append(
                        dict(
                            name=q["name"],
                            hash=q["hash"],
                            group=q["group"],
                            rep=r,
                            seed=q["seed"],
                            policy=p,
                            cohort=name,
                            lead=16 if name == "lead" else 0,
                            limit={"blind": 720, "lead": 736, "idle": 104}[name],
                        )
                    )
        rng.shuffle(block)
        order += block
    return original + extra, [q | dict(id=i) for i, q in enumerate(order)]


def seal():
    if (OUT / "freeze.json").exists() or (OUT / "live").exists():
        raise FileExistsError("test assigned")
    verify_low()
    plan, order = schedule()
    choice = select()
    write(OUT / "selection.json", choice)
    write(CFG / "programs.json", plan)
    write(OUT / "order.json", order)
    dest = OUT / "model"
    dest.mkdir()
    for mode, r in choice["selected"].items():
        src = OUT / "train" / r["name"]
        shutil.copyfile(src / "agent.pt", dest / (mode + ".pt"))
        shutil.copyfile(src / "actor.npz", dest / (mode + ".npz"))
    write(
        dest / "contract.json",
        dict(
            low=sha(OLD / "model/actor.npz"),
            margin=choice["margin"],
            scores="Shared 52-48-32-1 tanh MLP. Current controller first, alternate second. Incumbent bit off at opening.",
            features="Frozen V5 normalization, observed public timers, velocity from last window, ordered role history. No numerical IDs, future or case index.",
            cadence=4,
            physical_slots="Two fixed spawn IDs. Only observation order changes. No extra inference after death within a window.",
            controls=[0, 1, 2, 9, 10, 11, 6, 7, 8],
        ),
    )
    files = [
        *dest.glob("*"),
        *CFG.glob("*.json"),
        OUT / "order.json",
        OUT / "selection.json",
        OLD / "model/actor.npz",
        OLD / "model/agent.pt",
        OUT / "teacher/examples.npz",
        OUT / "teacher/states.npz",
        *(ROOT / "calibration/v51").glob("*.py"),
        *(ROOT / "src/skulgym/priority").glob("*.py"),
        ROOT / "calibration/v4live/bin/SkulGym.dll",
        *(ROOT / k for k in read(OLD / "final-lock.json")["files"]),
    ]
    write(
        OUT / "freeze.json",
        dict(
            locked=now(),
            actors=choice["selected"],
            low=sha(OLD / "model/actor.npz"),
            selectors={k: sha(dest / (k + ".npz")) for k in ("active", "opening")},
            files=manifest(files),
            order=len(order),
            test="20 programs, 3 repeats, each policy plays each once. All allocated outcomes retained. No interventions or retraining.",
            control="No action until damage or 104 ticks as separate risk check. 16-tick earlier transfer with the same physical deadline scored separately.",
            pairing="program + replicate; aggregate by physical opening. No common live random stream assumed.",
            sim_seeds=[87017, 80093, 513719],
            groups=POLICIES,
        ),
    )
    print(
        verify()["locked"],
        len(order),
        choice["strongest_dynamic"],
        [t["name"] for t in choice["selected"].values()],
    )


if __name__ == "__main__":
    seal()
