"""Reproduce the interruption from the immutable trace, while keeping
counterfactual continuation strictly separate from the historical outcome."""

from basech import *
from finite_stream import observe_clocks, encode
from chapter import Director, guard
from duel import Duel
from journey import view
from copy import deepcopy


def test_nested():
    signals = [
        (float("inf"), float("-inf"), [np.float32("nan")]),
        float("nan"),
        np.array([1.0, -2.0, np.inf]),
    ]
    source = {"kind": "decision", "data": signals}
    z = json.loads(encode(source))
    assert len(z["nonfinite_fields"]) == 5 and z["data"][0] == [None, None, [None]]
    assert z["data"][2] == [1.0, -2.0, None]
    print("PASS tuple, array, NumPy scalar, signed infinity and missing sample")


def checks(n="n08", i=0, replay=False):
    test_nested()
    ticket = runs(n, False)[i]
    assert ticket["status"] == "technical" and "Out of range float values" in ticket["error"]
    f = batch(n) / ticket["file"]
    assert sha(f) == ticket["sha256"]
    import collections

    t = 0
    last = None
    changes = []
    armed = False
    if replay:
        for e in stream(f):
            if e["kind"] == "spawn":
                c = Director(e["state"], {k: ticket[k] for k in ("arm", "entry", "panel")})
            if e["kind"] != "frame":
                continue
            d, k = c.select()
            if e["key"] != k:
                changes.append([t, e["key"], k])
            t += 1
            last = e["state"]
            result, end = c.tick(e["key"], last)
            assert not end
        assert t == ticket["frames"]
        d, key = c.select()
        assert d and d["t"] == t and json.loads(encode(d))["code"] == key
        print("REPLAY", t, len(changes), changes[:4], "new proposal", d["nav"], key)
    else:
        with gzip.open(f, "rb") as fd:
            for line in collections.deque(fd, maxlen=6):
                e = json.loads(line)
                if e["kind"] == "frame":
                    last = e["state"]
    t = last["frame"]
    assert t == ticket["frames"] == 88546
    slot = last["enemyNames"].index("AwakenLeiana")
    offset = 13 * slot + 10
    assert last["enemies"][offset] is None
    legacy = dict(visible=[(last["enemyIds"][slot], "", float("inf"), 2256.0)])
    try:
        typed(legacy)
    except ValueError as exc:
        print("OLD INPUT ERROR", str(exc))
    else:
        raise AssertionError("invalid phase accepted")
    assert json.loads(encode(legacy))["nonfinite_fields"] == [[["visible", 0, 2], "+Infinity"]]
    for reason in (2, 3, 4):
        sample = deepcopy(last)
        sample["enemyClockState"] = [1] * len(sample["enemyIds"])
        sample["enemyClockState"][slot] = reason
        sample["enemies"][offset] = 0.0
        sample["motionClockState"] = reason
        sample = observe_clocks(sample)
        assert sample["enemies"][offset] is None and sample["motionTime"] is None
        assert all(
            sample[k] == last[k]
            for k in ("items", "hp", "held", "enemyIds", "skill1Cd", "room", "gold", "events")
        )
        assert all(
            v == u
            for j, (u, v) in enumerate(zip(sample["enemies"], last["enemies"]))
            if j != offset
        )
        pred = Duel().plan(view(sample), t, None)
        assert pred["slot"] == last["enemyIds"][slot] and pred["visible"][0][2] is None
        assert guard(pred["code"]) >= 0
        assert json.loads(encode(pred))["slot"] == pred["slot"]
    print(
        "PASS recovered observation and valid next decision for",
        t,
        "without receiving a new world state",
    )


if __name__ == "__main__":
    checks(replay="--full" in sys.argv)
