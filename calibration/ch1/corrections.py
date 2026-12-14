"""Preserve paired deltas and the first disagreement in deployment/evidence."""

from basech import *
from inspectch import sample
from score55 import geometry


def compact(s):
    return (
        int(s["room"]),
        s["map"],
        round(s["footX"], 3),
        round(s["footY"], 3),
        round(s["vy"], 3),
        s["hp"],
        s["shield"],
        s["gold"],
        s["motionClip"],
        s["grounded"],
        s["airJumpCount"],
        s["dashReady"],
        tuple(
            sorted(
                (
                    a["kind"],
                    round(a["x"], 2),
                    round(a["y"], 2),
                    a["face"],
                    round(a["hp"], 2),
                    a["clip"],
                    round(a["age"], 2),
                )
                for a in entities(s)
            )
        ),
    )


def divergence(x, y):
    obs = act = effect = None
    row = {}
    for a, b in zip(sample(*x, None), sample(*y, None)):
        i, pre, decision, post = a
        j, pre2, d2, post2 = b
        if i != j:
            raise ValueError("frame mismatch")
        if obs is None and compact(pre) != compact(pre2):
            obs = i
        if effect is None and (post["dealt"], post["loss"], len(post["deaths"])) != (
            post2["dealt"],
            post2["loss"],
            len(post2["deaths"]),
        ):
            effect = i + 1
        if act is None and post["key"] != post2["key"]:
            act = i
            row.update(
                old=post["key"],
                new=post2["key"],
                old_task=decision["task"],
                new_task=d2["task"],
                old_nav=decision["nav"],
                new_nav=d2["nav"],
                old_x=pre["footX"],
                old_y=pre["footY"],
                new_x=pre2["footX"],
                new_y=pre2["footY"],
            )
        if None not in (obs, act, effect):
            break
    return row | dict(
        observation=obs,
        decision=act,
        effect=effect,
        same_prefix=int(act is not None and (obs is None or act < obs)),
    )


def table(name):
    return csvread(LOG / "results" / name / "episodes.csv")


def subgroup(n):
    q = read(lockfile(n))
    if q["kind"] in ("survey", "chapter-dev", "chapter-eval", "boss-dev"):
        return []
    compare = []
    data = table(n)
    if q["kind"] == "tune":
        ref = q["previous"]
        earlier = table(ref)
        for row in data:
            i = int(row["name"].split("-")[-1])
            other = earlier[q["origins"][i]]
            assert row["seed"] == other["seed"]
            compare.append((other, row))
    else:
        for key, subset in group(data, "seed"):
            rows = sorted(subset, key=lambda d: (d["arm"] != "A", d["arm"] != "simple", d["arm"]))
            if len(rows) < 2:
                continue
            for b in rows[1:]:
                compare.append((rows[0], b))
    res = []
    for a, b in compare:
        reference = a["phase"], int(a["id"])
        current = b["phase"], int(b["id"])
        line = dict(
            source=reference[0],
            i=reference[1],
            phase=current[0],
            j=current[1],
            panel=b["panel"],
            seed=b["seed"],
            room=b["room"],
            before=a["arm"],
            after=b["arm"],
            was=int(a["success"]),
            is_success=int(b["success"]),
            hp0=a.get("hp"),
            hp1=b.get("hp"),
            loss0=a.get("loss"),
            loss1=b.get("loss"),
            failed0=a.get("failure"),
            failed1=b.get("failure"),
            same_start=int(
                a["start_signature"] == b["start_signature"] and bool(a["start_signature"])
            ),
        )
        if not (int(a["technical"]) or int(b["technical"])):
            line.update(divergence(reference, current))
        res.append(line)
    return res


def payout(n):
    out = []
    for r in csvread(LOG / "results" / n / "transfer.csv"):
        if r["natural"] == "True":
            continue
        index = int(r["id"])
        begin = int(r["door"])
        end = int(r["ready"])
        for t, s, d, e in sample(n, index, None):
            if t > end:
                break
            z = e["state"]
            if not (begin <= t < end) and not (
                e["key"] == 98 and t >= begin - 300 or e["heal"] and t >= begin - 880
            ):
                continue
            if (
                s["items"] == z["items"]
                and s["gold"] == z["gold"]
                and s["hp"] == z["hp"]
                and e["key"] != 98
            ):
                continue
            out.append(
                dict(
                    batch=n,
                    id=index,
                    level=r["level"],
                    arm=r["arm"],
                    t=t,
                    door=begin,
                    elapsed=t - begin,
                    key=e["key"],
                    received=z["held"],
                    locked=int(z["blocked"]),
                    action=d["task"],
                    object=(d.get("object") or {}).get("category"),
                    gold=s["gold"],
                    post_gold=z["gold"],
                    hp=s["hp"],
                    post_hp=z["hp"],
                    item_change=s["items"] != z["items"],
                )
            )
    return out


if __name__ == "__main__":
    for name in sys.argv[1:]:
        dest = LOG / "comparison" / name
        dest.mkdir(parents=True, exist_ok=False)
        data = subgroup(name)
        if data:
            csvout(dest / "first-change.csv", data)
        if (LOG / "results" / name / "transfer.csv").exists():
            diff = payout(name)
            if diff:
                csvout(dest / "settlement.csv", diff)
        print(
            name,
            len(data),
            "same initial",
            sum(v["same_start"] for v in data),
            "same through first command",
            sum(v.get("same_prefix", 0) for v in data),
        )
