"""Archive integrity and end-to-end host times. Only complete locked sessions.
Do not infer client-per-frame throughput from launch time or GPU kernels."""

from basech import *
from datetime import datetime
from collections import defaultdict


def duration(a, b):
    return (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds()


def summarize(tag):
    dest = LOG / "integrity" / tag
    parts = []
    seeds = set()
    status = Counter()
    digest = set()
    sessions = []
    prior = sorted((read(f)["time"], f.stem) for f in ORDER.glob("*.json"))
    assert all((batch(n) / "session.json").exists() for _, n in prior)
    for when, name in prior:
        meta = read(lockfile(name))
        data = getdata(name)
        assert len(meta["plan"]) == len(data["trials"]) and data["lock"] == sha(lockfile(name))
        status[meta["kind"]] += len(meta["plan"])
        digest.add(data["fingerprint"])
        for launch in data["launches"]:
            assert launch["isolated"] and launch["game_exited"] and launch["removed"]
            assert launch["matched"] and launch["save_unchanged"]
            sessions.append(
                dict(
                    name=name,
                    client=launch["client"],
                    host=launch["host"],
                    started=launch["started"],
                    finished=launch["finished"],
                    first=launch["first"],
                    after=launch["after"],
                    version=data["version"],
                    assembly=data["assembly"],
                    plugin=data["plugin"],
                    build=data["build"],
                    fingerprint=data["fingerprint"],
                    checked=True,
                )
            )
        trials = data["trials"]
        real = [r for r in trials if r.get("frames") and r["status"] != "technical"]
        clocks = [duration(r["started"], r["finished"]) for r in real]
        count = sum(t["frames"] for t in real)
        elapsed = sum(clocks)
        for k, v in enumerate(trials):
            assert v["id"] == k and v["seed"] == meta["plan"][k]["seed"]
            if meta["kind"] == "chapter-eval":
                assert v["seed"] not in seeds
            seeds.add(v["seed"])
        if meta["kind"] == "chapter-eval":
            src = read(lockfile(meta["first_run"]))
            assert meta["policy_sources"] == src["policy_sources"]
            assert meta["networks"] == src["networks"]
            assert len(meta["plan"]) == 10
            assert [x["seed"] for x in trials] == [
                x
                for x in meta["allocation"]["all_draws"]
                if x not in meta["allocation"]["repeated"]
            ]
        parts.append(
            dict(
                name=name,
                scope=meta["kind"],
                lock=data["lock"],
                controller=meta["signature"],
                allocated=len(trials),
                launches=len(data["launches"]),
                timed=len(real),
                technical=sum(t["status"] == "technical" for t in trials),
                ticks=count,
                observation_seconds=round(elapsed, 4),
                rate=round(count / elapsed, 2) if elapsed else None,
                started=data["started"],
                finished=data["finished"],
                package=sha(batch(name) / "session.json"),
            )
        )
    assert len(digest) == 1
    seq = sorted(sessions, key=lambda v: v["started"])
    for i in range(1, len(seq)):
        assert seq[i - 1]["finished"] <= seq[i]["started"]
    dest.mkdir(exist_ok=False, parents=True)
    csvout(dest / "sessions.csv", seq)
    csvout(dest / "groups.csv", parts)
    seal(
        dest / "manifest.json",
        dict(
            fingerprint=next(iter(digest)),
            builds=sorted(set(x["build"] for x in seq)),
            releases=sorted(set(x["version"] for x in seq)),
            started=seq[0]["started"],
            finished=seq[-1]["finished"],
            counts=status,
            checked=len(seq),
            total=sum(status.values()),
            batches=len(parts),
            distinct_rng=len(seeds),
            files=manifest([dest / "sessions.csv", dest / "groups.csv", Path(__file__)]),
        ),
    )
    print(typed(read(dest / "manifest.json")))


if __name__ == "__main__":
    summarize(sys.argv[1])
