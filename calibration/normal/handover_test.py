"""Historical regression stops at the FIRST altered button. No later result is inferred."""

from basech import *
from settlement import Credits

# This particular n10 comparison requires its original movement and
# inventory policy. Isolate current receipt attribution as a single change.
ARCHIVE = LOG / "versions/n11/calibration/normal"
if __name__ == "__main__":
    original = read(lockfile("n11"))
    verify(original["files"])
    verify(original["dependencies"])
    sys.path.insert(0, str(ARCHIVE))
from chapter import Director

if __name__ == "__main__":
    assert Path(sys.modules["chapter"].__file__).resolve().parent == ARCHIVE
    assert Path(sys.modules["settlement"].__file__).resolve().parent == BASE
from copy import deepcopy
from inspectch import sample
from journey import view
from progress55 import available


def confirm(label):
    f = batch("n10") / "0000.jsonl.gz"
    v = runs("n10")[0]
    assert v["status"] == "boss_timeout" and sha(f) == v["sha256"]
    history = {}
    first = None
    keys = []
    collected = None
    for t, s, d, e in sample("n10", 0, None):
        if t == 0:
            c = Director(s, {k: v[k] for k in ("panel", "entry", "arm")})
        dec, actual = c.select()
        if actual != e["key"]:
            first = dict(
                t=t,
                old=e["key"],
                new=actual,
                task=c.dec["task"],
                nav=c.dec["nav"],
                blocked=s["blocked"],
            )
            print("FIRST", first, flush=True)
            break
        ev, finish = c.tick(actual, e["state"])
        assert not finish
        if t + 1 in (88773, 88895, 89287, 92722, 93673):
            proof = c.zone.encounter
            history[t + 1] = dict(
                stage=proof.phase,
                retired=proof.retired,
                end=proof.end,
                available=proof.authorized(e["state"]),
                kills=ev["deaths"],
                other=ev["unverified"],
                income=ev.get("outgoing"),
                raw_count=e["state"]["enemyCount"],
            )
            print(t + 1, typed(history[t + 1]), flush=True)
            if t + 1 == 92722:
                collected = (s, e["state"], e)
    assert history[88773]["stage"] == "transform" and not history[88895]["available"]
    assert history[89287]["stage"] == "awakened" and not history[89287]["end"]
    final = history[92722]
    assert (
        final["kills"] == [-466000]
        and final["income"][-1]["origin"] == "Quintessence"
        and final["income"][-1]["debit"] == 26
    )
    assert not final["available"] and not final["other"]
    assert history[93673]["raw_count"] == 1 and history[93673]["stage"] == "cutscene"
    assert (
        first
        and first["t"] >= 93673
        and not first["blocked"]
        and first["task"] == "approach_reward"
    )
    assert c.zone.encounter.authorized(s)
    # Counterfactual negative controls from the archived observation, never sent to the client.
    idx = c.zone.encounter.retired
    assert s["enemyIds"] == [idx] and len(s["items"]) == 9
    for case in ("projectile", "renew", "changed", "extra"):
        missed = deepcopy(c.zone.encounter)
        h = deepcopy(s)
        h["events"] = []
        if case == "projectile":
            h["orbs"] = [dict(id=700, src=321, x=h["footX"] + 1, y=h["footY"], vx=-0.17, vy=0)]
        elif case == "renew":
            h["enemyMotionClips"][0] = "Attack"
        elif case == "changed":
            h["enemies"][0] += 0.5
        else:
            h["enemies"] *= 2
            h["enemyCount"] = 2
            h["enemyIds"].append(101)
            h["enemyNames"].append("Guard")
            h["enemyMotionClips"].append("Attack")
        missed.update(s, h, t + 1, dict(deaths=[], unverified=[]))
        assert not missed.authorized(h), case
        assert missed.threat or missed.flyby
    a, b, e = collected
    for flag in ("Item", "Quintessence", "unknown"):
        event = deepcopy(e)
        w = Credits()
        w.activated.add("Centauros")
        h = deepcopy(b)
        if flag == "Item":
            for tag in h["events"]:
                if tag["dst"] == -466000:
                    tag.update(src=h["playerId"], tag="Item")
        if flag == "unknown":
            w.activated.clear()
        result = w.update(a, h, event, 5)
        assert result == {-466000}
        assert not w.update(a, h, event, 6)
        assert sum(w.report.values()) == 26
        if flag == "unknown":
            assert not event["deaths"]
        else:
            assert event["deaths"] == [-466000] and w.report[flag] == 26
    print(
        "PASS first change, queue, phase, nine-slot approach, new actor, delayed projectile, indirect kill and no double count"
    )
    out = LOG / "handover" / label
    out.mkdir(parents=True, exist_ok=False)
    seal(
        out / "checks.json",
        dict(
            fixture=v["sha256"],
            policy=sha(lockfile("n11")),
            scope="n11 original policy, current settlement; historical credit regression only",
            first=first,
            stages=history,
            source=manifest(
                [
                    (BASE if k in ("settlement.py", "handover_test.py") else ARCHIVE) / k
                    for k in (
                        "chapter.py",
                        "duel.py",
                        "settlement.py",
                        "aftercare.py",
                        "handover_test.py",
                        "journey.py",
                    )
                ]
            ),
        ),
    )


if __name__ == "__main__":
    confirm(sys.argv[1])
