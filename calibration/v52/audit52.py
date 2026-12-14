"""Raw event and observation replay. No score is taken on trust from the capture driver."""

from common52 import *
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
    data = lines(file)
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
    pilot = Pilot(nets, t["arm"], ids)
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
            ref = pilot.act(sensor, s["dashCd"])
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
        ids=ids,
        initial=start,
        prep=prep,
        frames=frames,
        decisions=decisions,
        world=world(s),
        miss=miss,
    )


def danger(f):
    wind = set()
    cover = set()
    for i, q in enumerate(f["actors"]):
        if not q or q["hp"] <= 0:
            continue
        if 0 < q["phase"] <= 45:
            wind.add(i)
            if -0.6 <= (f["x"] - 0.067 - q["x"]) * q["face"] <= 1.7:
                cover.add(i)
    return wind, cover


def measure(phase, t, tape, domain="live"):
    row = {k: t[k] for k in ("id", "arm", "name", "seed", "rep", "group", "lead")}
    row.update(
        domain=domain,
        phase=phase,
        stratum="continuous" if row["group"] == "continuous" else "pressure",
    )
    valid = t["status"] not in ("technical", "invalid", "binding", "room_change")
    row.update(
        status=t["status"],
        valid=int(valid),
        binding=int(t["status"] == "binding"),
        prefix=t.get("prefix_loss", 0),
    )
    if tape is None:
        return row | dict(win=0, clean=0, loss=0, frames=0)
    start = tape["initial"]
    decisions = tape["decisions"]
    fs = tape["frames"]
    targets = set(range(3))
    dead = set()
    deaths = []
    handoffs = []
    witness = set()
    cast = set()
    touched = set()
    cancel = set()
    hurt = set()
    stats = Counter()
    totals = Counter()
    prev = start
    firsthurt = None
    death_times = {}
    forced = 0
    source = []
    first_other = 0
    for step, f in enumerate(fs, 1):
        prior = dead.copy()
        wind, cover = danger(prev)
        newwind, _ = danger(f)
        contact = {z[0] for z in f["contacts"]}
        struck = set(f["casts"])
        interrupted = {
            k for k in wind if f["dealt"][k] > 0 and k not in struck and k not in newwind
        }
        stats["four_overlap"] += len(wind) >= 4
        stats["external_cast"] += len(f["ext_cast"]) + len(struck - targets)
        allnew = sorted(targets.intersection(f["killed"]) - prior)
        if not prior:
            witness |= wind & targets
            cast |= struck & targets
            touched |= contact & targets
            cancel |= interrupted & targets
            hurt |= {z[0] for z in f["contacts"] if z[2] > 0} & targets
            stats["three_alive"] += 1
            stats["two_wind"] += len(wind & targets) >= 2
            stats["three_wind"] += targets <= wind
            stats["two_cover"] += len(cover & targets) >= 2
            stats["three_cover"] += targets <= cover
            stats["four_before"] += len(wind) >= 4
            stats["sides"] += bool(
                any(o and o["x"] < prev["x"] for o in prev["actors"][:3])
                and any(o and o["x"] > prev["x"] for o in prev["actors"][:3])
            )
            if allnew:
                first_other = int(f["focus"] not in allnew)
        for k in allnew:
            death_times[k] = step
            deaths.append(step)
            dead.add(k)
        for k in allnew:
            left = targets - dead
            if left:
                handoffs.append((step, len((newwind | struck) & left), left))
        if f["focus"] != f["after"] and f["after"] >= 0:
            forced += 1
        if not firsthurt and f["loss"] > 0:
            firsthurt = step
        for k, seq, h, evade, immune, name in f["contacts"]:
            stats["contact"] += 1
            stats["avoided"] += bool(evade and h == 0)
            if h:
                d = decisions[(step - 1) // 4]
                out = k not in targets
                compressed = k < 0 or k not in (d["slot"], d["other"])
                stats["external"] += h * out
                stats["outside_pair"] += h * compressed
                stats["third_loss"] += h * (k == 2)
                stats["unseen_goal"] += h * (compressed and not out)
                stats["rear_loss"] += h * (k != d["slot"])
                source.append(
                    dict(
                        tick=step,
                        slot=k,
                        move=seq,
                        hp=h,
                        enemy=name,
                        external=out,
                        not_in_pair=compressed,
                        first=d["slot"],
                        second=d["other"],
                    )
                )
        stats["miss"] += bool(f["cast"] and not f["hit"])
        stats["multi"] += sum(a > 0 for a in f["dealt"][:3]) > 1
        stats["cast"] += int(f["cast"])
        stats["dash"] += int(f["dash"])
        stats["dealt"] += sum(f["dealt"][:3])
        stats["total_dealt"] += sum(f["dealt"])
        stats["loss"] += f["loss"]
        stats["early_loss"] += f["loss"] * (step <= t["lead"])
        stats["post1"] += f["loss"] * (len(prior) >= 1)
        stats["post2"] += f["loss"] * (len(prior) >= 2)
        stats["exchange"] += int(bool(allnew) and f["loss"] > 0)
        prev = f
    for key in "three_alive two_wind three_wind two_cover three_cover sides four_overlap four_before external_cast external outside_pair unseen_goal third_loss rear_loss contact avoided miss multi cast dash dealt total_dealt loss early_loss post1 post2 exchange".split():
        row[key] = stats[key]
    for j in range(2):
        at = deaths[j] if len(deaths) > j else None
        available = at and sum(x <= at for x in deaths) == j + 1
        remain = {k for k in targets if death_times.get(k, 9999) > (at or 9999)}
        next_hit = (
            next(
                (u for u, x in enumerate(fs[at:], 1) if any(x["dealt"][k] > 0 for k in remain)),
                None,
            )
            if available
            else None
        )
        row["follow" + str(j + 1)] = next_hit
        row["wind_after" + str(j + 1)] = int(
            bool(available) and any(v and a == at for a, v, _ in handoffs)
        )
    row["start_wind"] = len(danger(start)[0] & targets)
    row["start_coverage"] = len(danger(start)[1] & targets)
    row["start_cd"] = start["cd"]
    row["start_x"] = start["x"]
    row["start_hp"] = [o["hp"] if o else 0 for o in start["actors"][:3]]
    row["start_dx"] = [
        round(float(o["x"] - start["x"]), 4) if o else None for o in start["actors"][:3]
    ]
    row["start_phase"] = [o["phase"] if o else None for o in start["actors"][:3]]
    row["start_faces"] = [o["face"] if o else None for o in start["actors"][:3]]
    row["active"] = sum(d["active"] for d in decisions)
    row["request"] = sum(6 <= d["code"] <= 8 for d in decisions)
    row["actions"] = len(decisions)
    row["change_by_mask"] = sum(int(d.get("counter_changed", False)) for d in decisions)
    row["first_other"] = first_other
    row["forced"] = forced
    row["frames"] = len(fs)
    row["hp_gain"] = sum(f.get("hp_gain", 0) for f in fs)
    row["aligned"] = len(fs) - t["lead"]
    row["first_hurt"] = firsthurt
    row["deaths"] = death_times
    row["first"] = deaths[0] if deaths else None
    row["second"] = deaths[1] if len(deaths) > 1 else None
    row["missing"] = tape.get("miss", 0)
    row["win"] = int(valid and dead == targets and prev["hp"] > 0)
    row["clean"] = int(row["win"] and stats["loss"] == 0)
    row["strict"] = int(stats["three_cover"] > 0)
    row["strict_win"] = row["strict"] * row["win"]
    row["strict_clean"] = row["strict"] * row["clean"]
    row["four_plus"] = int(stats["four_before"] > 0)
    row["external_hit"] = int(stats["external"] > 0)
    row["sources"] = source
    for k, group in [
        ("wind", witness),
        ("cast", cast),
        ("contact", touched),
        ("hurt", hurt),
        ("interrupted", cancel),
        ("engaged", witness | cast | touched | cancel),
    ]:
        row["distinct_" + k] = len(group)
        row["all_" + k] = int(group == targets)
        row["third_" + k] = int(2 in group)
    row.update(tape["world"])
    return row
