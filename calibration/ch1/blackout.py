"""Offline metamorphic test of a frozen policy on one complete, sealed stream.
Never connects to a client or edits a capture. No changed state is scored.
The opening, chronological room transitions, scene availability and all
world-space measurements remain real. Actor identities retain equality only.
"""

from basech import *


def opaque(v):
    if not v:
        return v
    return int(v) * 13 + (11 if v > 0 else -11)


def mask_metadata(s, labels):
    result = s.copy()
    for key in (
        "seed",
        "route",
        "clues",
        "exitTypes",
        "paths",
        "stages",
        "hiddenDoor",
        "hiddenSeen",
        "wins",
        "tech",
        "emperorCleared",
    ):
        result.pop(key, None)
    if s["frame"] > 0:
        result.update(path=-91, stage=-92, node=-93)
    # The natural Entry validation and real chapter switch stay in the director.
    # Other nonempty scene names are replaced one to one by opaque names.
    if s["map"] and not s["map"].startswith("Entry("):
        result["map"] = labels.setdefault(s["map"], f"Hidden{len(labels)}(Clone)")
    displays = []
    for entry in s["objectNames"]:
        pieces = entry.split("/")
        if len(pieces) > 2 and "(Clone)" in pieces[1]:
            pieces[1] = "Scene(Clone)"
        displays.append("/".join(pieces))
    result["objectNames"] = displays
    result["playerId"] = opaque(s["playerId"])
    result["enemyIds"] = list(map(opaque, s["enemyIds"]))
    result["orbs"] = [o | dict(src=opaque(o["src"])) for o in s["orbs"]]
    result["events"] = [e | dict(src=opaque(e["src"]), dst=opaque(e["dst"])) for e in s["events"]]
    if "contactSource" in s:
        result["contactSource"] = opaque(s["contactSource"])
    return result


def test(n, i):
    i = int(i)
    task = runs(n)[i]
    q = read(lockfile(n))
    assert q["entry"] == "entry" and task["status"] == "second_control"
    f = batch(n) / task["file"]
    verify(q["files"])
    verify(q["dependencies"])
    assert sha(f) == task["sha256"]
    src = LOG / "versions" / n / "calibration/ch1"
    sys.path.insert(0, str(src))
    sys.modules.pop("basech", None)
    import chapter

    assert Path(chapter.__file__).resolve().parent == src.resolve()
    map_names = {}
    current = None
    found = None
    checks = Counter()
    for row in stream(f):
        kind = row["kind"]
        if kind == "intro":
            continue
        if kind == "spawn":
            state = mask_metadata(row["state"], map_names)
            actor = chapter.Director(
                state, dict(panel="deployment", entry="entry", arm=task["arm"])
            )
            continue
        if kind == "decision":
            assert found is None
            found = row
            continue
        if kind != "frame":
            raise AssertionError(kind)
        proposal, key = actor.select()
        checks["frames"] += 1
        assert key == row["key"], (n, i, checks["frames"], "key", key, row["key"])
        if found is not None:
            checks["decisions"] += 1
            assert proposal is not None
            for k in ("code", "nav", "task", "base"):
                assert proposal.get(k) == found.get(k), (n, i, actor.t, k)
            if found.get("slot"):
                assert proposal.get("slot") == opaque(found["slot"]), (n, i, actor.t, "binding")
                checks["targets"] += 1
        else:
            assert proposal is None
        found = None
        state = mask_metadata(row["state"], map_names)
        event, done = actor.tick(key, state)
        if done:
            assert actor.t == task["frames"] and done == task["status"]
    assert done == "second_control" and checks["frames"] == task["frames"]
    print(
        typed(
            dict(
                batch=n,
                index=i,
                source=task["sha256"],
                distinct_hidden_names=len(map_names),
                **checks,
                trial_metadata=False,
                instance_permutation=True,
                action_difference=0,
            )
        )
    )


if __name__ == "__main__":
    test(*sys.argv[1:])
