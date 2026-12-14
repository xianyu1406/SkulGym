"""Paired native-callback and independent reconstruction test. Never create
external outcomes from a synthetic mutation."""

from basech import *
from settlement import Credits
from reconcile import Accounting
from copy import deepcopy
from arena_lab import read_zone


def result(data):
    a = Credits()
    b = Accounting()
    found = []
    for step, old, now in data:
        event = dict(deaths=[], unverified=[])
        a.update(old, now, event, step)
        records, dead, flags = b.step(old, now, step, now["held"])
        live = [
            h
            for h in event.get("outgoing", [])
            if h["gear"] == "ManaGolem" and h["origin"] == "Quintessence"
        ]
        restated = [h for h in records if h["item"] == "ManaGolem" and h["kind"] == "Quintessence"]
        assert sorted((h["health_event"], h["debit"]) for h in live) == sorted(
            (h["event"], h["damage"]) for h in restated
        )
        found += restated
    return found


def analyze(tag):
    n = "n13b"
    v = runs(n)[1]
    path = batch(n) / v["file"]
    assert sha(path) == v["sha256"]
    records = [
        (step, old, e["state"])
        for step, old, d, e in read_zone(path, v["regions"][-1])
        if 86626 <= step <= 86880
    ]
    matched = result(records)
    assert (
        len(matched) == 1
        and matched[0]["activation"] == 86626
        and matched[0]["dead"]
        and matched[0]["damage"] == 7
        and matched[0]["left"] == 0
    )
    tests = []

    def reject(label, swap):
        data = records.copy()
        for frame in (0, 246, 254):
            data[frame] = deepcopy(data[frame])
        swap(data[0][2], data[246][2], data[254][2])
        assert not result(data), label
        tests.append(label)

    def change(z, kind, **params):
        next(h for h in z["events"] if h["kind"] == kind and h["src"] == matched[0]["src"]).update(
            params
        )

    reject("no press", lambda a, b, c: a.update(pressed=0))
    reject("missing receipt", lambda a, b, c: a.update(held=0))
    reject("no cooldown", lambda a, b, c: a.update(essenceCd=0))
    reject("two intros", lambda a, b, c: a["events"].append(a["events"][0] | dict(src=90000)))
    reject("hostile source", lambda a, b, c: a["enemyIds"].append(matched[0]["src"]))
    reject("intro broken", lambda a, b, c: change(b, "end", move=402))
    reject("cast broken", lambda a, b, c: change(c, "cast", move=54))
    reject("another actor", lambda a, b, c: change(b, "start", src=-123))
    reject("mistagged damage", lambda a, b, c: change(c, "try", tag="Item"))
    reject("different input", lambda a, b, c: a.update(essence="Another"))
    reject("shot", lambda a, b, c: change(c, "try", shot=90))
    reject("out of order", lambda a, b, c: change(c, "cast", id=999999))
    reject("expired", lambda a, b, c: c.update(essenceCd=0))
    reject("reused id", lambda a, b, c: c.update(playerId=-1))
    reject("interleaved frame", lambda a, b, c: change(c, "try", unity=10))
    reject("missing sweep", lambda a, b, c: change(c, "cast", key="Unlinked"))
    print(matched, len(tests), flush=True)
    dest = LOG / "regression" / tag
    dest.mkdir(parents=True, exist_ok=False)
    seal(
        dest / "proof.json",
        dict(
            case=[n, 1, 86880],
            raw=v["sha256"],
            matched=matched,
            rejected=tests,
            files=manifest([Path(__file__), BASE / "settlement.py", BASE / "reconcile.py"]),
        ),
    )


if __name__ == "__main__":
    analyze(sys.argv[1])
