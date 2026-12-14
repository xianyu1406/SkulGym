"""Derived tables from closed receipts only. No policy, fitting or allocation imports."""

from basech import *
from statistics import mean, median

LABELS = dict(
    historical="历史回归",
    loop="07 横移",
    fall="避险困难",
    lower="下降困难",
    untrained="单房泛化",
    pair="连续两房",
)
TYPE = {
    "unexplored path": "长时间无进展",
    "external / multiple contacts": "主要损失未绑定",
    "local loop": "局部循环",
    "after combat / path": "清敌后停滞",
    "transition / payout": "资源核对未过",
    "completion / latency": "交互或赶路超时",
    "combat / survival": "已知实体承伤",
    "technical": "技术异常",
    "fight / duration": "接战超时",
    "time / other": "其他时限",
}


def measurements(groups):
    facts = []
    gains = []
    exposure = []
    runtime = []
    stats = []
    for n in groups:
        rows = csvread(LOG / "results" / n / "episodes.csv")
        spec = read(lockfile(n))
        if spec["kind"] == "gate":
            verified = read(LOG / "results" / n / "gate.json")
            for p, desc in LABELS.items():
                checks = verified[p]
                count = checks["n"]
                facts.append(
                    dict(
                        batch=n,
                        group=p,
                        category=desc,
                        arm=spec["candidate"],
                        baseline=int(checks["baseline"]["success"]),
                        candidate=int(checks["candidate"]["success"]),
                        n=count,
                        death_A=int(checks["baseline"]["death"]),
                        death_candidate=int(checks["candidate"]["death"]),
                        met=bool(checks["passed"]) if p != "loop" else "separate",
                        overall=verified["passed"],
                    )
                )
            ex = LOG / "exposure" / (n + ".json")
            if ex.exists():
                v = read(ex)
                for m in v["families"]:
                    a = [r for r in v["probe_only"] if r["room"] == m]
                    sample = [
                        r
                        for r in rows
                        if r["room"] == m
                        and r["panel"] == "untrained"
                        and r["arm"] == spec["candidate"]
                    ]
                    exposure.append(
                        dict(
                            batch=n,
                            family=m,
                            unique_seeds=len(set(r["seed"] for r in sample)),
                            initial=len(
                                set(r["start_signature"] for r in sample if r["start_signature"])
                            ),
                            first_foes=len(set(r["roster"] for r in sample if r.get("roster"))),
                            passes=sum(int(r["success"]) for r in sample),
                            n=len(sample),
                            overlap=int(m in spec["exposure"]["development"]),
                            handoff=len(a),
                            frames=sum(r["duration"] for r in a),
                            prior=int(
                                m in spec["exposure"]["earlier"]
                                or m in spec["exposure"]["previous"]
                            ),
                        )
                    )
            for key, entries in group(rows, "panel"):
                base = [q for q in entries if q["arm"] == "A"]
                candidate = [q for q in entries if q["arm"] == spec["candidate"]]
                sums = lambda variable, ds: sum(float(r.get(variable) or 0) for r in ds)
                vals = {}
                for s in (
                    "loss",
                    "heal",
                    "shield",
                    "cap_linked",
                    "unbound",
                    "repeat",
                    "repeat_unbound",
                    "fall",
                    "kills",
                    "stall",
                    "death",
                    "rooms",
                    "success",
                    "rewards",
                    "miss",
                ):
                    a = sums(s, base)
                    b = sums(s, candidate)
                    vals[s + "0"] = a
                    vals[s + "1"] = b
                    vals[s + "_change"] = b - a
                gains.append(dict(batch=n, group=key["panel"], n=len(base), **vals))
        files = LOG / "faults" / n / "failure-index.csv"
        if files.is_file():
            details = csvread(files)
            assert len(details) == sum(not int(q["success"]) for q in rows)
            for label, rules in group(details, "arm", "category"):
                stats.append(
                    dict(
                        batch=n,
                        arm=label["arm"],
                        category=TYPE.get(label["category"], label["category"]),
                        n=len(rules),
                        examples=typed([int(k["id"]) for k in rules]),
                    )
                )
        session = getdata(n)
        length = (
            datetime.datetime.fromisoformat(session["finished"])
            - datetime.datetime.fromisoformat(session["started"])
        ).total_seconds()
        ticks = sum(int(v.get("frames") or 0) for v in session["trials"])
        times = [
            (
                datetime.datetime.fromisoformat(v["finished"])
                - datetime.datetime.fromisoformat(v["started"])
            ).total_seconds()
            for v in session["trials"]
            if v.get("finished")
        ]
        runtime.append(
            dict(
                batch=n,
                n=len(rows),
                seconds=round(length, 3),
                ticks=ticks,
                frames_per_second=round(ticks / max(length, 0.001), 2),
                median_episode_seconds=round(median(times), 3) if times else None,
                recorded_bytes=sum(p.stat().st_size for p in batch(n).glob("*.gz")),
                clean=int(
                    all(
                        session[flag]
                        for flag in (
                            "matched",
                            "save_unchanged",
                            "isolated",
                            "removed",
                            "game_exited",
                        )
                    )
                ),
            )
        )
    return facts, gains, exposure, runtime, stats


def export(stamp):
    from panels import panel_list

    folder = LOG / "tables" / stamp
    folder.mkdir(parents=True, exist_ok=False)
    stages = list(dict.fromkeys(q["name"] for q in panel_list()))
    items = measurements(stages)
    for name, rows in zip(
        ("acceptance", "differences", "layout-audit", "performance", "failure-counts"), items
    ):
        if rows:
            csvout(folder / (name + ".csv"), rows)
    print(stages, [len(q) for q in items])


if __name__ == "__main__":
    export(sys.argv[1])
