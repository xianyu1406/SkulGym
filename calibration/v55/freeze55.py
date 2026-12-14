from common55 import *


def freeze(name, plan, notes, extra=()):
    p = OUT / (name + "-lock.json")
    if p.exists() or (OUT / name).exists():
        raise FileExistsError(name)
    seq = OUT / (name + "-order.json")
    write(seq, plan)
    inputs = [
        OUT / "v54-snapshot.json",
        seq,
        *extra,
        ROOT / "calibration/v4live/bin/SkulGym.dll",
        ROOT / "reports-v5/model/actor.npz",
        V54 / "critic/critic.pt",
        V53 / "model/guard.npz",
        V52 / "model/selected.npz",
        ROOT / "calibration/v54/pilot54.py",
        ROOT / "calibration/v54/navigation54.py",
        C54 / "utility.json",
        C54 / "enemies.json",
    ]
    code = list(PKG.glob("*.py"))
    snapshot = OUT / "versions" / name
    snapshot.mkdir(parents=True, exist_ok=False)
    for q in code:
        (snapshot / q.name).write_bytes(q.read_bytes())
    record = dict(
        time=now(),
        name=name,
        n=len(plan),
        modes=sorted(set(t["arm"] for t in plan)),
        protocol=notes,
        files=manifest(inputs + code),
    )
    write(p, record)
    print(name, len(plan), sha(p), record["modes"], flush=True)


def census(name, n, seed):
    used = {int(r["seed"]) for r in csvread(OUT / "previous-seeds.csv")}
    for path in OUT.glob("census*-order.json"):
        used.update(r["seed"] for r in read(path))
    rng = random.Random(seed)
    plan = []
    while len(plan) < n:
        k = rng.randrange(1000000, 90000000)
        if k not in used:
            plan.append(dict(name="S%03d" % len(plan), arm="census", seed=k))
            used.add(k)
    freeze(
        name,
        plan,
        dict(
            stage="Map identity only, no actions after first control. Complete unfiltered order. Exclude old seeds.",
            rng=seed,
        ),
        [OUT / "previous-seeds.csv"],
    )
