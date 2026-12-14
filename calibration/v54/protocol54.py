"""Fixed prospective main panels. These may only be generated once in the original experiment."""

from common54 import *
from freeze54 import freeze, order
from screen54 import task


def inputs():
    files = [
        ROOT / "calibration/v54" / (v + ".py")
        for v in (
            "pilot54",
            "encounter54",
            "evidence54",
            "navigation54",
            "protocol54",
            "scale54",
            "training54",
            "heldout54",
        )
    ]
    files.extend(sorted((ROOT / "src/skulgym/tactics").glob("*.py")))
    files.extend(
        [
            ROOT / "tactics-native/src/lib.rs",
            ROOT / "configs/v2/motion.json",
            ROOT / "calibration/v53/threat53.py",
            ROOT / "src/skulgym/duel/signals.py",
            OUT / "search/selection.json",
            OUT / "extended/selection.json",
            OUT / "critic/critic.pt",
            OUT / "screen/session.json",
            OUT / "eligibility.csv",
        ]
    )
    files.extend(
        CFG / f
        for f in (
            "B.json",
            "utility.json",
            "selected.json",
            "enemies.json",
            "search.json",
            "validation.json",
            "independent.json",
        )
    )
    return list(files)


def plans():
    b = order(read(CFG / "B.json"), ["near", "nearest_live", "ranged", "manual", "tuned"], 3, 54242)
    graph = []
    for z in [17, 729]:
        for n in (8, 25, 42, 55):
            q = [0] * 3 + [2] * n
            graph.append(
                task(
                    z,
                    "C%02d" % len(graph),
                    q,
                    "ledge" if z == 17 else "obstacle",
                    "C",
                    "high" if z == 17 else "beyond",
                    limit=650,
                )
            )
    c = order(graph, ["linear", "eta", "utility", "route"], 2, 54343)
    cont = []
    for z in (17, 694):
        for n in (9, 27, 47):
            cont.append(task(z, "D%02d" % len(cont), [0] * 4 + [2] * n, "post", "D", limit=720))
    d = order(cont, ["neutral", "continue"], 2, 54444)
    return b, c, d


if __name__ == "__main__":
    b, c, d = plans()
    files = inputs()
    freeze(
        "B",
        b,
        files,
        "20 new screened positions, 5 arms, 3 repetitions. Same V5 frozen combat, emergency and one-window hold. Use reachable exposed casters and immutable goals. Complete three, then safety, cumulative and worst loss, performance, idle and switch costs. No live reselection.",
    )
    freeze(
        "C",
        c,
        files,
        "8 prefixes, 2 reps, 4 modes. First positive hit on the original higher ledge keeper or the original Ent beyond the wall. Compare line, graph time, time plus risk, directed navigation. Same 650-tick deadline.",
    )
    freeze(
        "D",
        d,
        files,
        "6 prefixes, 2 reps. Hold the same nearest controller until exact triple. Observe 150 more physical ticks with all neutral inputs versus ongoing control. No retakes.",
    )
