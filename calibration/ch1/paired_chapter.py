"""Describe same-seed developmental repeats without aligning by future outcomes."""

from basech import *
from impact_view import revised, Archive
from itertools import zip_longest
from inspectch import sample


def summary(s):
    # Instance ids, engine-global counters, map tags, allocator metadata and
    # timestamps are not suitable for comparing independent processes.
    position = lambda x: None if x is None else round(float(x), 4)
    body = [
        s.get(k)
        for k in (
            "chapter",
            "room",
            "map",
            "blocked",
            "dialogue",
            "facing",
            "grounded",
            "hp",
            "maxHp",
            "shield",
            "gold",
            "items",
            "essence",
            "motionClip",
            "skull",
            "cleared",
        )
    ]
    body.extend(
        position(s.get(k)) for k in ("footX", "footY", "vx", "vy", "dashCd", "skill1Cd", "skill2Cd")
    )
    world = sorted(
        (q["kind"], position(q["x"]), position(q["y"]), q["hp"], q["clip"], position(q["age"]))
        for q in entities(s)
    )
    view = sorted(
        (v["category"], position(v["x"]), position(v["y"]), v["active"], v["popup"]) for v in obj(s)
    )
    rays = [round(v, 3) for v in s["rays"]]
    return dict(body=body, mobs=world, displays=view, rays=rays)


def key(v):
    return hashlib.sha256(typed(v).encode()).hexdigest()


def compare(a, b, i):
    action = None
    first_signal = None
    initial = []
    equal_ticks = 0
    for tick, (p, q) in enumerate(zip_longest(sample(a, i, None), sample(b, i, None))):
        if p is None or q is None:
            action = dict(t=tick, kind="different_length", key1=None, key2=None, context=[])
            break
        current = p[1], q[1]
        if first_signal is None or tick == 0:
            vals = list(map(summary, current))
            if not tick:
                initial = list(map(key, vals))
            if vals[0] != vals[1]:
                first_signal = dict(
                    frame=tick, changed=[k for k in vals[0] if vals[0][k] != vals[1][k]]
                )
        if p[3]["key"] != q[3]["key"]:
            action = dict(
                t=tick,
                kind="distinct_keys",
                key1=p[3]["key"],
                key2=q[3]["key"],
                context=[
                    dict(
                        room=s["room"],
                        scene=s["map"],
                        hp=s["hp"],
                        x=round(s["footX"], 3),
                        y=round(s["footY"], 3),
                        task=d["task"],
                        nav=d["nav"],
                        decision=d["code"],
                    )
                    for _, s, d, _ in (p, q)
                ],
            )
            break
        equal_ticks += 1
    return dict(
        first1=initial[0] if initial else None,
        first2=initial[1] if initial else None,
        first_match=bool(initial and initial[0] == initial[1]),
        same_key_frames=equal_ticks,
        prior_signal=first_signal["frame"] if first_signal else None,
        changed=typed(first_signal["changed"]) if first_signal else "",
        at=action["t"] if action else None,
        keys=typed([action["key1"], action["key2"]]) if action else "",
        where=typed(action["context"]) if action else "",
    )


def pair(n, previous, a, b, i):
    shared = []
    for x, y in zip(a.get("rooms", []), b.get("rooms", [])):
        if x["map"] != y["map"] or not x["confirmed"] or not y["confirmed"]:
            break
        if x["chapter"] != "Chapter1" or y["chapter"] != "Chapter1":
            break
        shared.append((x, y))
    output = dict(
        reference=previous,
        name=n,
        id=i,
        seed=a["seed"],
        status_previous=a["status"],
        status_now=b["status"],
        shared=len(shared),
        cleared_a=sum(x["confirmed"] for x in a.get("rooms", [])),
        cleared_b=sum(y["confirmed"] for y in b.get("rooms", [])),
        shared_loss_a=sum(x["took"] for x, y in shared),
        shared_loss_b=sum(y["took"] for x, y in shared),
        shared_heal_a=sum(x["healed"] for x, y in shared),
        shared_heal_b=sum(y["healed"] for x, y in shared),
        endhp_a=a.get("hp"),
        endhp_b=b.get("hp"),
        full_a=a["full"],
        full_b=b["full"],
    )
    if "technical" not in (a["status"], b["status"]):
        output.update(compare(previous, n, i))
    return output


def main(n):
    q = read(lockfile(n))
    previous = q["development_recheck"]
    assert q["kind"] == "chapter-dev" and previous
    x, y = runs(previous), runs(n)
    assert len(x) == len(y) and all(a["seed"] == b["seed"] for a, b in zip(x, y, strict=True))
    arc = Archive(ROOT)
    xa, xb = revised(arc, previous), revised(arc, n)
    rows = [pair(n, previous, a, b, i) for i, (a, b) in enumerate(zip(xa, xb, strict=True))]
    keys = list(dict.fromkeys(k for r in rows for k in r))
    out = LOG / "pairs" / n
    out.mkdir(exist_ok=False, parents=True)
    csvout(out / "correspondence.csv", [{k: q.get(k) for k in keys} for q in rows])
    receipt = dict(
        previous=previous,
        now=n,
        n=len(rows),
        initial_equal=sum(bool(v.get("first_match")) for v in rows),
        observed_change_no_later_than_input=sum(v.get("prior_signal") is not None for v in rows),
        advances=sum(z["cleared_b"] > z["cleared_a"] for z in rows),
        regressions=sum(z["cleared_b"] < z["cleared_a"] for z in rows),
        ties=sum(z["cleared_b"] == z["cleared_a"] for z in rows),
        previous_success=sum(z["full_a"] for z in rows),
        current_success=sum(z["full_b"] for z in rows),
        identities=manifest(
            [lockfile(n), lockfile(previous), out / "correspondence.csv", Path(__file__)]
        ),
    )
    seal(out / "report.json", receipt)
    print(typed(receipt))


if __name__ == "__main__":
    for n in sys.argv[1:]:
        main(n)
