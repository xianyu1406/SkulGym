"""Strict campaign milestones from independently recomputed telemetry.
Partial traces and unrecognized bosses cannot yield a pass. Evidence IDs are
reported per encounter; never used by the policy.
"""

import sys, json, argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from independent import Archive
from audit import inspect_group, STAGES


def linked(a):
    return bool(
        a["attributed"] > 0
        and a["zero"]
        and a["killed"]
        and a["last_hit"]
        and a["last_hit"] == a["zero"]
        and a["zero"] <= a["killed"] <= a["zero"] + 6
    )


def first_boss(z, tick):
    roots = [a for a in z["actors"] if a["name"] == "Yggdrasil" and a["maxhp"] > 0]
    if len(roots) != 1:
        return False
    a = roots[0]
    refill = [t for t, pre, after in a["refills"] if pre <= 1 and after >= a["maxhp"] - 0.01]
    return bool(
        linked(a)
        and tick == a["killed"]
        and len(refill) == 1
        and a["start"] < refill[0] < a["zero"]
        and a["attributed"] >= 2 * a["maxhp"] - 1
        and z["zero"] is not None
        and z["zero"] >= a["killed"]
    )


def sisters(z, tick):
    first = [a for a in z["actors"] if a["name"] in ("LeianaShortHair", "LeianaLongHair")]
    second = [a for a in z["actors"] if a["name"] == "AwakenLeiana"]
    if (
        len(first) != 2
        or len({x["name"] for x in first}) != 2
        or len(second) != 1
        or len({q["uid"] for q in first + second}) != 3
    ):
        return False
    fallen = [q for q in first if linked(q)]
    if len(fallen) != 1:
        return False
    cut = fallen[0]["killed"]
    remaining = next(u for u in first if u["uid"] != fallen[0]["uid"])
    final = second[0]
    release = z.get("transformation_release")
    if not linked(final) or tick != final["killed"] or not release or release["final"] != tick:
        return False
    if not (all(v["maxhp"] > 0 for v in first + second) and max(v["start"] for v in first) < cut):
        return False
    if not (remaining.get("awakened_at") and remaining.get("transform_until")):
        return False
    return bool(
        cut
        < remaining["awakened_at"]
        <= remaining["transform_until"]
        < final["start"]
        < tick
        <= release["chest"]
    )


# Stage-specific proof requires observed semantics. There is no catch-all pass.
VALIDATORS = {"Chapter1": first_boss, "Chapter2": sisters}


def chapter_evidence(row, key):
    rooms = [r for r in row["records"] if r["chapter"] == key]
    idx = STAGES.index(key)
    pos = next((e for e in row["entries"] if e["chapter"] == key), None)
    if not rooms or not pos:
        return dict(key=key, status="absent")
    ready = pos["ready"] is not None
    counters = [e for e in row["counters"] if e[2] == key and e[4] - e[3] == 1]
    ok = []
    seen = []
    check = VALIDATORS.get(key)
    for tick, room, _, old, new in counters:
        z = next((r for r in rooms if r["room"] == room), None)
        if z is None:
            continue
        signals = [
            dict(
                actor=a["uid"],
                name=a["name"],
                start=a["start"],
                last_hit=a["last_hit"],
                final=a["zero"],
                kill=a["killed"],
                damage=a["attributed"],
            )
            for a in z["actors"]
            if a["maxhp"] > 300
        ]
        b = dict(tick=tick, room=room, pre=old, after=new, signals=signals)
        seen.append(b)
        if not ready or not check or not check(z, tick):
            continue
        if key == "Chapter2":
            precursor = next(
                a
                for a in z["actors"]
                if a["name"] in ("LeianaShortHair", "LeianaLongHair") and linked(a)
            )
            if not any(
                rr == room and t == precursor["killed"] and after == old
                for t, rr, _, before, after in counters
            ):
                continue
        if idx + 1 < len(STAGES):
            following = next((e for e in row["entries"] if e["chapter"] == STAGES[idx + 1]), None)
            if not (
                following
                and following["ready"]
                and z["door"]
                and (
                    z["door"]["cleared"]
                    if key != "Chapter2"
                    else z.get("transformation_release") and following.get("engaged")
                )
                and tick <= z["door"]["t"] < following["t"] <= following["ready"]
            ):
                continue
        elif row["receipt"] != "victory" or row["hp"] <= 0:
            continue
        ok.append(b)
    return dict(
        key=key,
        ready=ready,
        rooms=len(rooms),
        counter_events=seen,
        status="passed" if len(ok) == 1 else "unconfirmed" if ready else "no_control",
    )


def judge(r):
    if r["label"] == "technical":
        return dict(
            id=r["id"],
            seed=r["seed"],
            victory=False,
            stages=[],
            reason="technical",
            issues=r["warnings"],
        )
    results = [chapter_evidence(r, k) for k in STAGES]
    reason = "incomplete"
    if r["warnings"]:
        reason = "audit"
    elif (
        all(m["status"] == "passed" for m in results)
        and [u["chapter"] for u in r["entries"]] == STAGES
    ):
        if r["receipt"] == "victory" and r["label"] == "ending_candidate" and r["hp"] > 0:
            reason = "normal_victory"
    return dict(
        id=r["id"],
        seed=r["seed"],
        victory=reason == "normal_victory",
        stages=results,
        reason=reason,
        frames=r["frames"],
        receipt=r["receipt"],
        issues=r["warnings"],
        sha=r["raw"],
    )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--root", type=Path, default=Path.cwd())
    p.add_argument(
        "--summary-only",
        action="store_true",
        help="exploratory check of cached summaries, no acceptance",
    )
    p.add_argument("--output", type=Path)
    p.add_argument("names", nargs="+")
    a = p.parse_args()
    arc = Archive(a.root)
    data = {}
    for n in a.names:
        source = (
            arc.read("reports-normal/results/" + n + "/audit.json")
            if a.summary_only
            else inspect_group(arc, n)
        )
        rows = [judge(r) for r in source]
        data[n] = rows
        print(
            n,
            len(rows),
            [
                sum(
                    s["status"] == "passed" and s["key"] == chapter
                    for r in rows
                    for s in r["stages"]
                )
                for chapter in STAGES
            ],
            "verified wins" if not a.summary_only else "candidates",
            sum(r["victory"] for r in rows),
        )
    if a.output:
        a.output.parent.mkdir(exist_ok=True, parents=True)
        with a.output.open("x", encoding="utf8") as f:
            json.dump(dict(cached=a.summary_only, episodes=data), f, indent=1)


if __name__ == "__main__":
    assert __debug__
    main()
