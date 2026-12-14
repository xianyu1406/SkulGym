"""The registration is fail-closed. Preserve the precise source of each batch."""

from common56 import *

SEARCH = ("12", "33", "31", "03", "07", "19")
DEVELOP = ("18", "34", "09", "21")
REGRESSION = ("02", "10", "16", "17", "25", "27")


def freeze(name, rows, protocol, extras=()):
    p = OUT / (name + "-lock.json")
    if p.exists() or (OUT / name).exists():
        raise FileExistsError(name)
    seq = OUT / (name + "-order.json")
    write(seq, rows)
    snapshot = OUT / "versions" / name
    snapshot.mkdir(parents=True, exist_ok=False)
    files = [
        seq,
        OUT / "v55-snapshot.json",
        *extras,
        ROOT / "reports-v5/model/actor.npz",
        ROOT / "calibration/v55surface/bin/SkulGym.dll",
        ROOT / "calibration/v4live/bin/SkulGym.dll",
    ]
    files += [
        ROOT / "calibration/v55" / (q + ".py")
        for q in ("episode55", "control55", "travel55", "surface55", "progress55", "common55")
    ]
    files += list(CFG.glob("*.json"))
    for f in sorted(PKG.glob("*.py")):
        if name.startswith("census") and f.name not in (
            "capture56.py",
            "freeze56.py",
            "common56.py",
        ):
            continue
        if f.name in (
            "capture56.py",
            "policy56.py",
            "common56.py",
            "freeze56.py",
            "ledger56.py",
            "risk56.py",
            "route56.py",
            "register56.py",
            "probe56.py",
        ):
            (snapshot / f.name).write_bytes(f.read_bytes())
            files.append(f)
    write(
        p,
        dict(
            time=now(),
            name=name,
            n=len(rows),
            protocol=protocol,
            modes=sorted(set(v["arm"] for v in rows)),
            files=manifest(files),
        ),
    )
    print(name, len(rows), sha(p))


def prior():
    used = {int(q["seed"]) for q in csvread(V55 / "previous-seeds.csv")}
    for p in V55.glob("*/session.json"):
        used.update(t["seed"] for t in read(p)["trials"])
    return used


def census(name="census", count=239, seed=563315):
    occupied = prior()
    for path in OUT.glob("census*-order.json"):
        occupied.update(q["seed"] for q in read(path))
    rng = random.Random(seed)
    rows = []
    while len(rows) < count:
        n = rng.randrange(100000000, 990000000)
        if n not in occupied:
            rows.append(dict(seed=n, name="ingress-%04d" % len(rows), arm="census"))
            occupied.add(n)
    freeze(
        name,
        rows,
        dict(
            purpose="Natural first control and family lookup only; no input post-control. Exclude every previous campaign seed.",
            seed=seed,
            priority=SEARCH,
        ),
    )


if __name__ == "__main__":
    census()
