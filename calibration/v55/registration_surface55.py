"""Additional sensor study. Never overwrite or silently relabel a first examination."""

from cohort55 import *

SENSOR = ROOT / "calibration/v55surface"


def reserves():
    assigned = {v[0] for rows in split().values() for v in rows}
    pool = [t for p in SURVEYS for t in trials(p) if t["seed"] not in assigned]
    return {m["map"]: [t["seed"] for t in rows] for m, rows in group(pool, "map")}


def pilots():
    p = reserves()
    return design(
        [(p[c][0], c) for c in ("02(Clone)", "27(Clone)", "18(Clone)", "25(Clone)")], ["near"]
    )


def same(phase):
    records = read(OUT / (phase + "-order.json"))
    return [v for v in records if v["arm"] == "near"]


def register(name, rows, why):
    prior = ["K1", "S1", "T1"]
    if not all((OUT / p / "session.json").exists() for p in prior):
        raise RuntimeError("finish blinded series first")
    for p in prior:
        if len(trials(p)) != len(read(OUT / (p + "-order.json"))):
            raise ValueError("incomplete series")
    note = read(CFG / "exam.json") | dict(
        surface=True,
        panel=name,
        study=why,
        amendment="Post-freeze follow-up. Identical combat, defence, claim and scoring. Add causal radial surface visibility and route feedback. All attempts, no outcome-based exclusion. No first-test credit.",
    )
    freeze(
        name,
        rows,
        note,
        [
            *assets(),
            SENSOR / "Surface.cs",
            SENSOR / "build.ps1",
            SENSOR / "bin/SkulGym.dll",
            *(OUT / p / "session.json" for p in prior),
        ],
    )


def primary():
    register(
        "P0",
        pilots(),
        "Engineering on reserved seeds only. Active room families already exposed. No rating.",
    )


if __name__ == "__main__":
    primary()
