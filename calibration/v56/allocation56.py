"""Disjoint pilot, development factorial, stress, held-out, and two-room allocations."""

from register56 import *

SURVEYS = ("census", "census2")
MAIN = ("blind", "testseen", "regress", "chain")


def design():
    pools = cases(SURVEYS)
    # Order fixed in first admission protocol. No use of an outcome or route.
    fresh = [s for s in SEARCH if len(pools.get(s + "(Clone)", [])) >= 5][:3]
    assert len(fresh) == 3
    previous = {
        v["map"]
        for ph in read(V55 / "panels.json")
        for t in old_trials(ph)
        for v in [t, *t["loads"]]
    }
    assert not previous.intersection(s + "(Clone)" for s in fresh)
    novel = [(pools[q + "(Clone)"][i], q + "(Clone)") for q in fresh for i in range(5)]
    # Never use any loaded V5.5 episode seed in a new group.
    used = set(t["seed"] for t in read(OUT / "pilot-order.json"))
    used.update(z for z, _ in novel)

    def pick(families, n):
        selected = []
        for f in families:
            k = f + "(Clone)"
            valid = [z for z in pools[k] if z not in used]
            if len(valid) < n:
                raise ValueError(("need more natural states", k, n, len(valid)))
            x = valid[:n]
            used.update(x)
            selected.extend((z, k) for z in x)
        return selected

    dev = pick(DEVELOP, 2)
    seen = pick(DEVELOP, 1)
    chain = pick(REGRESSION, 1) + pick(DEVELOP, 1)
    known = []
    for r in REGRESSION:
        p = "N" if r in ("02", "10", "27") else "K1"
        t = next(q for q in old_trials(p) if q["map"] == r + "(Clone)" and q["arm"] == "near")
        known.append((t["seed"], t["map"]))
    assert not used & prior() and len(used) == 41
    return dict(dev=dev, blind=novel, testseen=seen, chain=chain, regress=known)


def development():
    pools = design()
    write(CFG / "cohorts.json", pools)
    metric = dict(
        primary="Number of complete rooms followed by number of deaths (fewer), long stalls (fewer), then all-assignment HP with failure=0 (higher), repeated damage and time (lower).",
        rule="Choose one of B,C,D by lexicographic rank on the eight development cases only. A remains production by default if candidate fails holdout.",
        tolerance="Regression gate: at most one fewer confirmed exit in six known starts and no additional deaths. Success claims require no exit loss and no death increase. Track separate standstill cost even after exit.",
        limit="3800 input ticks per room, same bounded natural transitions, no retakes. Stall threshold 480. Two entries require two resource-preserving crossings, actual second combat and third-room response.",
        stop="All four development arms once per start. Freeze once. Original allocations retained even after terminal, execution or sensor failures. No further fitting on held-out games.",
    )
    write(CFG / "selection.json", metric)
    register(
        "dev",
        plan(pools["dev"], "ABCD", 562820),
        "Independent factorial development, 8 new starts, two in each development family.",
        [OUT / s / "session.json" for s in SURVEYS],
    )
    print("reserve", pools)


if __name__ == "__main__":
    development()
