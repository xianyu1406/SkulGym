"""Validate the in-engine switch telemetry against independent motion and input records."""
from __future__ import annotations

import collections
import struct

from air_handover import audit, decks, read_table, digest, number, SWAP, FULL
from anticipate_swap import propose, learn


def require(ok, message):
    if not ok:
        raise ValueError(message)


def b(x, key):
    require(x[key] in ("0", "1"), "boolean " + key)
    return x[key] == "1"


def target_change(a, c):
    if a is None:
        return None
    if (int(c["tick"]) != int(a["tick"])+1 or c["room"] != a["room"]
            or c["version"] != a["version"]):
        return None
    if not (b(a,"requested") and b(c,"requested")) or min(int(a["to"]), int(c["to"]))<0:
        return None
    if (int(c["sampled"])!=FULL or int(c["held"])!=int(a["mask"])
            or not b(a,"actorReady") or not b(c,"actorReady") or b(a,"inputLock") or b(c,"inputLock")):
        return "unconfirmed"
    shifted = a["to"] != c["to"]
    if not b(a, "fought") or not b(c, "fought"):
        return "no_battle_pair_shift" if shifted else "no_battle_pair"
    focus = a["battleActor"] != c["battleActor"]
    if focus:
        return "both" if shifted else "enemy_only"
    return "support_only" if shifted else "neither"


def reconstruct(r, row, geometry, history):
    tick, age = int(r["tick"]), int(r["age"])
    src, dst = int(r["source"]), int(r["target"])
    key = int(r["room"]), int(r["version"])
    valid = (not b(r, "ground") and src != dst and (*key,src) in geometry and (*key,dst) in geometry
             and 0 <= age < 120 and b(r,"actorReady") and not b(r,"inputLock") and r["head"] and
             r["nextForm"] and int(r["facing"]) in (-1,1) and number(r,"width")>0)
    if not valid:
        return dict(n=0, votes=0, count={"ground":0}, sources=[], initial=False, warn=False, predictions={"both":0.})
    mask = int(row["proposed"] if b(row, "voluntary") else row["issued"])
    which = mask & 3
    e = dict(t=tick, deck=geometry[(*key, dst)], half=number(r, "width"), vx=number(r, "vx"),
             x=number(r, "x"), facing=int(r["facing"]), dt=number(r, "dt"),
             side=-1 if which==1 else 1 if which==2 else 0)
    pool = [v for v in history.get(r["nextForm"], []) if v["t"]+8 < tick]
    return propose(e,pool)


def certify(proof, logged):
    actual = tuple(int(logged[k]) for k in ("cases","priorGround","outside","inside","high","lastSample"))
    expected = (proof["n"], proof["count"]["ground"], proof["votes"], int(proof["initial"]),
                int(proof["warn"]), max(proof["sources"], default=-1))
    require(actual == expected, "forecast at " + str(logged["tick"]) + " " + str((actual,expected)))
    error = abs(proof["predictions"]["both"] - number(logged,"prediction"))
    require(error <= .00002, "forecast displacement")
    return error


def inspect(folder):
    events = audit(folder)
    raw = {s["t"]:s for s in events["events"]}
    records = list(read_table(folder/"switch-history.tsv"))
    ticks = [int(v["tick"]) for v in records]
    require(all(s<t for s,t in zip(ticks,ticks[1:])), "order")
    actual = {int(r["tick"]) for r in records if b(r,"rising")}
    require(actual==raw.keys(), "not all final requests are visible")
    geometry = decks(folder)
    tape = [x[0] for x in struct.iter_unpack("<I", (folder/"actions.bin").read_bytes())]
    keep = set(ticks)
    selected = {}
    count = collections.Counter()
    changes = []
    prev = None
    for r in read_table(folder/"steering.tsv"):
        t = int(r["tick"])
        if t in keep:
            selected[t] = r
        category = target_change(prev,r)
        if category:
            count[category] += 1
            if category in ("both","support_only","enemy_only"):
                changes.append(dict(t=t,kind=category,previous=int(prev["to"]),now=int(r["to"]),
                          before=int(prev["battleActor"]),after=int(r["battleActor"]),room=int(r["room"])))
        prev = r
    samples = {}
    buckets = collections.defaultdict(list)
    for t,e in sorted(raw.items()):
        if e["phase"] in ("ground","air"):
            point = learn(e)
            if point:
                samples[t] = point
                buckets[e["following"]].append(point)
    learned = set()
    errors = []
    actions = []
    feedback = collections.Counter()
    for r in records:
        t = int(r["tick"])
        require(t in selected and int(r["issued"]) == tape[t], "action tape or missing tick")
        state = selected[t]
        for a,c in (("current","head"),("next","nextForm"),("version","version"),("room","room"),
                    ("facing","facing"),("ground","ground"),("actor","battleActor"),("fight","fought"),
                    ("support","target"),("age","age")):
            require(r[a]==state[c], "state field " + a)
        status = int(r["resolved"])
        feedback[str(status)] += 1
        if status == 1:
            orig = int(r["origin"])
            require(orig in samples and orig not in learned and t==orig+8, "unobserved training update")
            e = raw[orig]
            require(r["learned"]==e["following"],"wrong actor")
            errors.extend([abs(number(r,"move")-samples[orig]["z"]),abs(number(r,"half")-samples[orig]["half"])])
            learned.add(orig)
        elif status < 0:
            require(int(r["origin"]) in raw and int(r["origin"]) not in samples, "rejected sample")
        if not (b(r,"voluntary") or b(r,"rising")):
            continue
        if b(r,"voluntary"):
            require(b(r,"fight") and (int(r["proposed"]) & SWAP) and int(r["danger"]) in (0,1), "proposal")
        check = reconstruct(state,r,geometry,buckets)
        errors.append(certify(check,r))
        trial = raw.get(t)
        actions.append(dict(t=t,offered=b(r,"voluntary"),issued=b(r,"rising"),air=not b(r,"ground"),
            key=int(r["issued"]),offer=int(r["proposed"]),hazard=int(r["danger"]),
            forecast=number(r,"forecast"),expected=number(r,"expected"),shield=number(r,"shield"),
            dash=b(r,"ready"),close=int(r["near"]),edge=int(r["support"]),role=r["next"],warn=check["warn"],
            inputs=check["sources"],observed=trial.get("following") if trial else None,
            contact=trial.get("outcome") if trial else None, hurt=trial.get("first_loss") if trial else None))
    require(samples.keys()==learned, "missed sample")
    require(max(errors,default=0) <= .00002, "update discrepancy")
    return dict(n=len(tape), requests=len(actual), voluntary=sum(v["offered"] for v in actions),
                overrides=sum(v["offered"] and not v["issued"] for v in actions),
                learned=len(learned), max_error=max(errors,default=0.), feedback=dict(feedback),
                warntime_us=sum(number(r,"quoteMicros") for r in records),
                observed_work_us=sum(number(r,"workMicros") for r in records),
                joint=dict(count), changes=changes, decisions=actions, files={**events["files"],
                "switch-history.tsv":digest(folder/"switch-history.tsv")},
                scope="Work time is only for logged events. Actor ids are meaningful within the same scene only.")
