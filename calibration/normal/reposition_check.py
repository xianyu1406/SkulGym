"""Measure opportunities, not successes. No input is sent."""

from basech import *
from journey import view
from control_replay import hide
from reposition import ReturnStep
from terrain import Graph
from arena_lab import read_zone


def test(n, i):
    v = runs(n)[i]
    p = batch(n) / v["file"]
    assert sha(p) == v["sha256"]
    out = []
    for z in v["regions"]:
        if not z["mid"]:
            continue
        g = Graph()
        controller = ReturnStep()
        trials = []
        for t, raw, d, e in read_zone(p, z):
            s = view(hide(raw))
            g.trace(s, t - 1)
            controller.sense(s)
            if d["t"] != t - 1:
                continue
            g.update(s, t - 1)
            value = controller.request(s, t - 1, d, g)
            if value["code"] != d["code"]:
                assert value["code"] == 15 and s["skill2Ready"]
                trials.append(value["return_info"] | dict(t=t - 1, scene=z["room"]))
        out.extend(trials)
        print(n, i, z["room"], len(trials), trials[:2])
    return dict(name=n, i=i, source=sha(p), hypotheses=out)


if __name__ == "__main__":
    path = LOG / "regression" / sys.argv[1]
    path.mkdir(exist_ok=False, parents=True)
    seal(path / "files.json", manifest([BASE / "reposition.py", BASE / "reposition_check.py"]))
    for key in sys.argv[2:]:
        n, i = key.split("/")
        seal(path / (n + "-" + i + ".json"), test(n, int(i)))
