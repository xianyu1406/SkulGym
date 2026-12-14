"""Summarize complete attempts (including failures); growth of a partial
trajectory is never evidence of a win. No gameplay imports."""

from basech import *
from collections import Counter


def trajectory(q, n):
    item = dict(
        name=n,
        id=q["id"],
        arm=q["arm"],
        seed=q["seed"],
        status=q["status"],
        sha=q.get("sha256"),
        file=q["file"],
    )
    zones = q.get("regions", [])
    result = item | dict(
        t=q.get("frames"),
        hp=q.get("hp"),
        loss=q.get("loss"),
        healing=q.get("heal"),
        shield=q.get("shield"),
        unresolved=q.get("unresolved"),
        anomalies=len(q.get("anomalies", [])),
        rooms=len(zones),
        last_chapter=zones[-1]["chapter"] if zones else "",
        last_map=zones[-1]["map"] if zones else "",
        end=q.get("ending"),
        error=q.get("error"),
    )
    for i in range(1, 6):
        k = "Chapter" + str(i)
        entered = next((v for v in q.get("arrivals", []) if v["chapter"] == k), None)
        result[k] = None if not entered else entered["ready"]
        result[k + "_rooms"] = sum(z["chapter"] == k for z in zones)
    floors = []
    for p, z in enumerate(zones):
        left = p + 1 < len(zones)
        hp = zones[p + 1]["entry"]["hp"] if left else q["hp"]
        floors.append(
            item
            | dict(
                chapter=z["chapter"],
                room=z["room"],
                name_map=z["map"],
                mode=z["kind"],
                at=z["start"],
                length=z["duration"],
                enter=z["entry"]["hp"],
                after=hp,
                lost=z["loss"],
                healed=z["heal"],
                absorbed=z["shield"],
                endcap=z["last"]["cap"],
                start_gold=z["entry"]["gold"],
                gold=z["last"]["gold"],
                before="|".join(z["entry"]["items"]),
                after_items="|".join(z["last"]["items"]),
                essence=z["last"]["essence"],
                enemies="|".join(sorted(set(z["actor_types"]))),
                cleared=z["zero"],
                kills=len(z["killed"]),
                left=int(left),
                actions=typed(dict(Counter(z["actions"]).most_common(4))),
            )
        )
    return result, floors


def records(name):
    q = read(lockfile(name))
    meta = getdata(name)
    led = meta["trials"]
    assert len(led) == len(q["plan"]) and sha(lockfile(name)) == meta["lock"]
    episodes = []
    rooms = []
    for i, (t, p) in enumerate(zip(led, q["plan"], strict=True)):
        assert t["id"] == i and all(t[k] == v for k, v in p.items())
        if t.get("sha256"):
            assert sha(batch(name) / t["file"]) == t["sha256"]
        a, b = trajectory(t, name)
        episodes.append(a)
        rooms.extend(b)
    out = LOG / "results" / name
    out.mkdir(exist_ok=True, parents=True)
    dest = out / "overview.json"
    summary = dict(
        name=name,
        group=q["kind"],
        dist=q["sample"],
        trials=len(led),
        status=Counter(v["status"] for v in led),
        reached={str(j): sum(bool(x["Chapter" + str(j)]) for x in episodes) for j in range(1, 6)},
        frames=sum(x["t"] or 0 for x in episodes),
        rooms=len(rooms),
        session=sha(batch(name) / "session.json"),
        version=q["signature"],
    )
    if dest.exists():
        assert read(dest) == summary
    else:
        csvout(out / "starts.csv", episodes)
        if rooms:
            csvout(out / "scenes.csv", rooms)
        seal(dest, summary)
    print(typed(summary))
    return summary


if __name__ == "__main__":
    for n in sys.argv[1:]:
        records(n)
