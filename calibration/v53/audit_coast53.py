"""Raw event and observation replay. No score is taken on trust from the capture driver."""

from common53 import *
from coast53 import Coast as Driver
from audit52 import danger, measure
from pilot52 import Pilot, networks, expand, sense_real, inference, logits
from score52 import bind, damage, world
import numpy as np
from collections import Counter
from statistics import median


def people(state, ids, origin):
    raw = sense_real(state, ids)
    result = []
    for k, q in enumerate(raw["objects"]):
        if not q:
            result.append(None)
            continue
        result.append(
            dict(
                x=round(state["x"] + q["dx"] - origin, 5),
                hp=q["hp"],
                face=q["face"],
                phase=round(q["progress"] * 105) if q["action"] == "Attack" else 0,
                hit=q["action"].startswith("Hit"),
            )
        )
    return result


def body(s, ids, origin):
    return dict(
        x=round(s["x"] - origin, 5),
        hp=s["hp"],
        face=s["facing"],
        mode=s["motionClip"] or s["actionType"],
        cd=round(42 * s["dashCd"]),
        actors=people(s, ids, origin),
    )


def audit(phase, t, nets):
    file = OUT / phase / t["file"]
    assert sha(file) == t["sha256"]
    data = [q for q in stream(file) if q["kind"] != "after"]
    spawn = data[0]["state"]
    ids = bind(spawn)
    assert ids == t["ids"] and len(set(ids)) == len(ids)
    assert (
        spawn["chapter"] == "Chapter1"
        and not spawn["items"]
        and spawn["skull"] == "Skul"
        and not any(spawn["traits"])
        and spawn["difficulty"] == -1
    )
    tech = t["status"] in ("binding", "technical", "invalid", "room_change")
    if len(ids) != t["count"] or t["map"] != t["room"]:
        assert tech
        return None
    origin = spawn["x"]
    driver = Driver(nets, t["arm"], ids)
    pilot = driver.core
    driver.tracker.observe(spawn)
    s = spawn
    decisions = []
    frames = []
    prep = []
    sensor = None
    miss = 0
    player = s["playerId"]
    names = dict(zip(s["enemyIds"], s["enemyNames"]))
    others = {}
    for r in data[1:]:
        kind = r["kind"]
        if kind == "initial":
            assert len(prep) == len(t["keys"])
            sensor = sense_real(s, ids)
            assert r["visible"] == sensor
            assert (r["uses"], r["window"]) == (pilot.h.uses, pilot.h.window)
            start = body(s, ids, origin)
            if not tech:
                assert (
                    s["hp"] == 100
                    and not s["taken"]
                    and s["grounded"]
                    and not s["blocked"]
                    and all(sensor["objects"][:3])
                )
            continue
        if kind == "decision":
            assert len(frames) == r["t"] == 4 * len(decisions)
            foot = s["footX"]
            dt = 0.0
            ref = driver.act(s, sensor)
            for key in ref:
                if key == "obs":
                    np.testing.assert_allclose(r[key], ref[key], atol=1e-6)
                else:
                    assert r[key] == ref[key], (t["id"], r["t"], key)
            z = np.asarray(r["obs"], np.float32)
            prior = 0.4 * inference(nets["low"], z[:80])
            if "set" in nets:
                full = int((prior + logits(nets["set"], z)).argmax())
                mask = int((prior + logits(nets["set"], z, True)).argmax())
                ref["counter_changed"] = full != mask
                ref["full_class"] = full
                ref["masked_class"] = mask
            ref["t"] = r["t"]
            decisions.append(ref)
            continue
        old = s
        s = r["state"]
        driver.tracker.observe(s)
        names.update(zip(s["enemyIds"], s["enemyNames"]))
        key = r["key"]
        assert s["playerId"] == player and s["room"] == spawn["room"] and s["map"] == spawn["map"]
        assert s["frame"] == old["frame"] + 1 and s["unityFrame"] == old["unityFrame"] + 1
        assert s["held"] == key % 3 + (32 if 6 <= key <= 8 else 64 if key >= 9 else 0)
        d = damage(s, ids, old)
        if kind == "prep":
            assert key == t["keys"][len(prep)]
            pilot.h.tick(d["dash"], s["dashReady"])
            prep.append(body(s, ids, origin) | dict(code=key, loss=d["loss"]))
            continue
        assert kind == "frame" and r["before"] == pilot.slot
        c = decisions[-1]
        assert expand(c["code"], 4)[len(frames) % 4] == key
        for name, val in d.items():
            assert val == r[name]
        # Independent check on the observed HP deltas, repeated callbacks and death timing.
        if not tech:
            assert not d["unverified"] and not pilot.dead.intersection(d["killed"])
            # Gains do not erase damage. Reconcile independent contact and total-taken ledgers.
            assert old["hp"] - s["hp"] <= d["loss"] + 1e-4
            assert abs(s["taken"] - old["taken"] - d["loss"]) < 1e-4
            assert abs(sum(z[2] for z in d["contacts"]) - d["loss"]) < 1e-4
            for k in d["killed"]:
                assert d["dealt"][k] > 0
                assert any(
                    e["kind"] == "health"
                    and e["src"] == player
                    and e["dst"] == ids[k]
                    and e["hp"] == 0
                    and e["amount"] > 0
                    for e in s["events"]
                )
                assert any(
                    e["kind"] == "death" and e["src"] == ids[k] and e["dead"] for e in s["events"]
                )
        sensor = sense_real(s, ids)
        pilot.tick(sensor, d["dash"], d["killed"])
        for k in pilot.dead:
            sensor["objects"][k] = None
        assert r["after"] == pilot.slot
        dt += s["dt"]
        if len(frames) % 4 == 3:
            pilot.vx = (s["footX"] - foot) / dt
        v = body(s, ids, origin)
        v["hp_gain"] = s["hp"] - old["hp"] + d["loss"]
        casts = []
        extra_cast = []
        for ev in s["events"]:
            if ev["kind"] == "cast" and ev["src"] != player:
                if ev["src"] in ids:
                    casts.append(ids.index(ev["src"]))
                else:
                    extra_cast.append(names.get(ev["src"], "unknown"))
        contacts = [
            (ids.index(e[0]) if e[0] in ids else -1, *e[1:], names.get(e[0], "unknown"))
            for e in d["contacts"]
        ]
        unmatched = d["loss"] - sum(vv[2] for vv in contacts)
        if unmatched > 0:
            contacts.append((-1, 0, unmatched, False, False, "unattributed"))
        for k, o in enumerate(v["actors"]):
            if k in pilot.dead:
                v["actors"][k] = None
            elif not o:
                miss += 1
        frames.append(
            v
            | dict(
                code=key,
                focus=r["before"],
                after=r["after"],
                other=c["other"],
                safe=bool(s["evasion"]),
                casts=casts,
                ext_cast=extra_cast,
                contacts=contacts,
                dealt=d["dealt"],
                killed=d["killed"],
                loss=d["loss"],
                cast=d["cast"],
                swing=d["swing"],
                dash=d["dash"],
                hit=bool(d["hits"]),
                dt=s["dt"],
                frame=s["frame"],
            )
        )
    if sensor is None:
        assert tech
        return None
    if not tech:
        assert len(frames) == t["frames"] and len(decisions) == (len(frames) + 3) // 4
        assert (t["status"] in ("clean", "damaged")) == (
            all(j in pilot.dead for j in range(3)) and s["hp"] > 0
        )
        assert t["loss"] == sum(f["loss"] for f in frames)
        assert len(frames) <= t["limit"]
    return dict(
        tracker=dict(driver.tracker.stats),
        ids=ids,
        initial=start,
        prep=prep,
        frames=frames,
        decisions=decisions,
        world=world(s),
        miss=miss,
    )
