"""Where would previously recorded injuries have reached an actionable decision?"""
from __future__ import annotations
from collections import Counter
import json
from air_handover import FULL,digest,read_table
from movement_inputs import inputs
from injury_windows import effects
from joint_binary import read_tape
from early_contact import label


def check(v,msg):
    if not v:raise ValueError(msg)


def anchor(tick):
    return ((tick-3)//6)*6 if tick>=3 else None


def opportunity(tick,room,states,final,log,poses,observed):
    t=anchor(tick)
    if t is None:return None,"no_earlier_tick"
    check(3<=tick-t<=8,"delay")
    if states[t]["room"]!=room:return t,"earlier_room"
    if t not in observed:return t,log[t]["reason"]
    q=observed[t]
    if not q["valid"]:return t,"unsupported"
    if not q["ready"]:
        if q["prior"]&32:return t,"previous_dash_key"
        return t,"not_ready"
    y,status=label(states,final,t)
    if y is None:return t,status
    check(y[0]==1,"unrepresented increase")
    return t,"available"


def availability(moment,states,poses,knowledge=None):
    d=moment["t"];room=moment["room"]
    seen=readable=active=eligible=locked=0
    attempts=[];near_poses=0;last_evasion=None
    fallback=[]
    for lag in range(1,min(d,48)+1):
        t=d-lag
        if states[t]["room"]!=room:break
        current=states[t];key=current["mask"]
        if key&32 and not current["held"]&32:attempts.append(lag)
        p=poses.get(t)
        if p is not None:
            near_poses+=1
            if last_evasion is None and p["evade"]=="1":last_evasion=lag
        if not 3<=lag<=8:continue
        seen+=1
        if knowledge is not None:p=knowledge.get(t)
        if p is None or int(p["sampled"])!=FULL:continue
        readable+=1;active+=int(p["evade"]=="1");locked+=int(p["inputLock"]=="1")
        if p["dash"]=="1"and p["evade"]=="0"and p["inputLock"]=="0"and not current["held"]&32 and current["valid"]:
            eligible+=1;fallback.append(lag)
    check(seen<=6,"interval")
    status="possible"if eligible else "unavailable"if readable==6 else "unknown"
    return dict(scope=seen,seen=readable,active=active,locked=locked,suitable=eligible,alternate=fallback,status=status,
        prior_press=attempts,near_poses=near_poses,last_evasion=last_evasion)


def report(items):
    breakdown=Counter(x["gate"]for x in items)
    with_keys=[x for x in items if x["gate"]=="available"]
    missed=[x for x in items if x["gate"]!="available"]
    blocked=[x for x in items if x["gate"]in ("not_ready","previous_dash_key","dashing")]
    result=dict(n=len(items),amount=sum(v["change"]for v in items),status=dict(breakdown),
         accepted=len(with_keys),accepted_windows=len({(r["tag"],r["t0"])for r in with_keys}),
         lost_without_dash=len(blocked),recently_issued=sum(bool(v["sparse"]["prior_press"])for v in blocked),
         early_estimate=sum(bool(x.get("threats"))for x in with_keys),expense={k:sum(x["change"]for x in items if x["gate"]==k)for k in breakdown})
    for which in ("sparse","dense"):
        if any(x.get(which)is None for x in items):continue
        result[which]=dict(all=dict(Counter(x[which]["status"]for x in items)),
            outside=dict(Counter(x[which]["status"]for x in missed)),
            blocked=dict(Counter(x[which]["status"]for x in blocked)),
            recently_active=sum(x[which]["active"]>0 for x in blocked))
    return result


def measure(play,trained_ticks=None,dense=None):
    key=play.parent.name
    states=inputs(play)
    poses={int(r["tick"]):r for r in read_table(play/"steering.tsv")}
    final=json.loads((play/"episode.json").read_bytes())
    forecasts={x["t"]:dict(ready=x["body"]["canDash"],valid=x["result"]["valid"],prior=x["prior"],n=len(x["risks"]))for x in read_tape(play/"joint-inputs.bin")}
    coverage=list(read_table(play/"joint-coverage.tsv"))
    check(len(coverage)==len(states)and all(int(r["tick"])==t and int(r["final"])==states[t]["mask"]for t,r in enumerate(coverage)),"actions")
    check(set(forecasts)=={i for i,r in enumerate(coverage)if r["capture"]=="1"},"identities")
    items=[]
    for e in effects(states,final["end"]):
        if e["change"]<=0:continue
        t,g=opportunity(e["t"],e["room"],states,final,coverage,poses,forecasts)
        items.append(dict(**e,t0=t,tag=key,gate=g,sparse=availability(e,states,poses),
            dense=None if dense is None else availability(e,states,poses,dense),
            threats=forecasts[t]["n"]if t in forecasts and states[t]["room"]==e["room"]else None))
    if trained_ticks is not None:
        check({x["t0"]for x in items if x["gate"]=="available"}==set(trained_ticks),"same positive windows")
    return dict(events=items,summary=report(items),files={f:digest(play/f)for f in
        ("outcomes.tsv","steering.tsv","actions.bin","episode.json","joint-inputs.bin","joint-coverage.tsv")})
