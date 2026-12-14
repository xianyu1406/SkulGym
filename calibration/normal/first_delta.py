"""Run the candidate against the beginning of a closed, immutable episode.
Stop at the first different key; never feed it an impossible successor.
"""

from basech import *
from chapter import Director, guard
from control_replay import hide
from perf_meter import Profile, perf_counter_ns


def inspect(n, i):
    v = runs(n, False)[i]
    src = batch(n) / v["file"]
    assert v["status"] not in ("technical", "active") and sha(src) == v["sha256"]
    t = 0
    last = None
    ctl = None
    dim = {"entry": v["entry"], "arm": v["arm"], "panel": v["panel"]}
    report = dict(raw=v["sha256"], keys=0)
    with gzip.open(src, "rb") as file:
        for l in file:
            e = json.loads(l)
            if e["kind"] == "spawn":
                ctl = Director(hide(e["state"]), dim)
                continue
            if e["kind"] == "decision":
                last = e
                continue
            if e["kind"] != "frame":
                continue
            decision, k = ctl.select()
            guard(k)
            if e["key"] != k:
                report.update(
                    at=t,
                    before=last,
                    after=ctl.dec,
                    observed=ctl.prev["footX"],
                    original=e["key"],
                    proposed=k,
                )
                break
            _, stop = ctl.tick(k, hide(e["state"]))
            t += 1
            report["keys"] = t
            if stop:
                report["stopped"] = stop
                break
    return report


if __name__ == "__main__":
    out = LOG / "regression" / sys.argv[1]
    out.mkdir(parents=True, exist_ok=False)
    seal(out / "files.json", manifest([*BASE.glob("*.py"), *CONF.glob("*.json")]))
    for sample in sys.argv[2:]:
        n, i = sample.split("/")
        row = inspect(n, int(i))
        seal(out / (n + "-" + i + ".json"), row)
        print(
            sample,
            row["keys"],
            row.get("original"),
            row.get("proposed"),
            (row.get("before") or {}).get("nav"),
            (row.get("after") or {}).get("nav"),
            flush=True,
        )
