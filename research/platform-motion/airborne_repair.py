"""Read the last visible repair signal within disjoint, input-confirmed airborne episodes."""
from __future__ import annotations
from collections import Counter
from statistics import median
import math
import struct

from air_handover import read_table
from cooldown_receipts import read_access, on
from jump_witness import binary,flag,require
from observation_packets import sign

COLUMNS=("room version mask held sampled source target from to age movement ceiling guided dash evade air "
         "actorReady inputLock ground requested planStage facing").split()
HORIZONS=(1,3,6,12)


def load(play,additional):
    controls=[v[0]for v in struct.iter_unpack("<I",(play/"actions.bin").read_bytes())]
    rows={}
    for q in read_table(play/"steering.tsv"):
        t=int(q["tick"])
        require(0<=t<len(controls) and int(q["mask"])==controls[t] and t not in rows,"measured input")
        r={k:int(q[k])for k in COLUMNS}
        for k in ("damageTaken","x","y","width","height","vx","vy","error","dt"):
            r[k]=float(q[k]) if q[k] else None
            require(r[k] is None or math.isfinite(r[k]),"nonfinite state")
        r.update(t=t,head=q["head"],actor=int(q.get("battleActor")or 0),action=q["action"],
                 observed=None,available=None,output=None,additional=None)
        rows[t]=r
    require(list(rows)==sorted(rows),"navigation order")
    if "outcomes.tsv" in additional:
        n=0
        for q in read_table(play/"outcomes.tsv"):
            t=int(q["tick"])
            require(t==n and int(q["mask"])==controls[t],"actual actor outcomes")
            n+=1
            if t in rows:
                require(rows[t]["room"]==int(q["room"]),"action scene")
                rows[t]["output"]=float(q["dealt"])
        require(n==len(controls),"missing actor outcome")
    if "availability.bin" in additional:
        n=0
        for q in read_access(play/"availability.bin"):
            t=q["t"];n+=1
            if t in rows:
                rows[t]["available"]={k:on(q,k) for k in ("evading","ready","invulnerable","has_motion")}
        require(len(controls)==n,"availability")
    if "jump-events.bin" in additional:
        audit={}
        for q in binary(play/"jump-events.bin",audit):
            t=q["t"]
            if t in rows:
                r=rows[t]
                require(q["room"]==r["room"] and q["held"]==r["held"] and q["key"]==r["mask"],"native actions")
                r["observed"]={k:flag(q,k) for k in ("block","bound","ignore","valid","seen","capacity")}
                r["additional"]=dict(capacity=q["capacity"],used=q["used"],buttons=q["buttons"])
        require(audit["n"]==len(controls),"native motion stream")
    return rows,len(controls)


def cut(a,b):
    if not a or not b or a["t"]+1!=b["t"]:return "missing"
    if a["room"]!=b["room"] or a["version"]!=b["version"]:return "scene"
    if a["head"]!=b["head"]:return "changed"
    if b["sampled"]!=262143 or a["mask"]!=b["held"]:return "input"
    if not b["actorReady"] or b["inputLock"]:return "inactive"
    return None


def condition(q):
    if q["ground"]:return "ground"
    if not q["actorReady"] or q["inputLock"] or q["sampled"]!=262143:return "unavailable"
    if not q["requested"] or min(q["source"],q["target"],q["to"])<0:return "no_destination"
    if q["evade"] or q["available"] and q["available"]["evading"]:return "evading"
    if q["mask"]&~3:return "other_input"
    if q["observed"] is None:return "no_native"
    obs=q["observed"]
    if not obs["seen"] or not obs["valid"]:return "no_valid_event"
    if obs["block"] or obs["bound"] or obs["ignore"]:return "restricted"
    return "available"


def controls(q):
    reason=condition(q)
    action=q["additional"]
    independent=q["observed"]
    capacity=None
    if action and independent["capacity"]:
        if min(action["capacity"],action["used"])>=0:
            capacity=action["capacity"]>action["used"]
    launch=bool(capacity and not q["ceiling"] and not q["held"]&16)
    possible=q["available"]
    dash=bool(q["dash"] and possible and possible["ready"] and not q["held"]&32)
    direction=sign(q["mask"])
    prior=sign(q["held"])
    return dict(cause=reason,horizontal=direction,style="still"if not direction else
            "reverse" if prior and prior!=direction else "continue"if prior else "initial",
            remaining=capacity,raw_jump=launch,raw_dash=dash,
            next_jump=reason=="available"and launch,possible_dash=reason=="available"and dash)


def measure(t, rows, until, outcome, launched, entered, first):
    q=rows[t]
    stop=min(t+120,until)
    target=q["target"];goal=q["to"];source=q["source"]
    r=rows[stop]
    complete=bool(stop==until and outcome=="landed")
    floor=r["from"] if complete else None
    group=("unknown" if floor is None or floor<0 or min(source,target,goal)<0 else
           "edge" if floor==target else "goal" if floor==goal else "returned" if floor==source else "other")
    released=None;new_actor=None;new_support=None;retarget=None;lost=None
    span=0
    events=Counter()
    for k in range(t,stop):
        p=rows[k]
        if p["mask"]&~3:events["non_trivial"]+=1
        if p["mask"]&32:events["dash"]+=1
        if p["mask"]&16 and not p["held"]&16:events["jump"]+=1
        if p["actor"] and q["actor"] and p["actor"]!=q["actor"]and new_actor is None:
            new_actor=k-t
        if p["requested"] and p["to"]!=goal and new_support is None:new_support=k-t
        if not p["requested"]and lost is None:lost=k-t
        if (p["source"],p["target"])!=(source,target)and retarget is None:retarget=k-t
        if (condition(p)=="available" and goal==p["to"] and
                (p["source"],p["target"])==(source,target) and new_actor is None):
            if released is None:released=k-t
            if span==k-t:span+=1
    prior=rows[launched]if launched is not None else None
    def diff(a,b,k):
        return b[k]-a[k] if a and a[k]is not None and b[k] is not None else None
    return dict(t=t,stage=q["planStage"],room=q["room"],version=q["version"],head=q["head"],source=source,
            target=target,goal=goal,actor=q["actor"],age=q["age"],x=q["x"],y=q["y"],vx=q["vx"],vy=q["vy"],
            start=launched,since_start=t-launched if launched is not None else None,
            action=q["action"],key=q["mask"],can=controls(q),observed=q["observed"],permission=q["available"],
            available=span,released=released,holding=q["held"],start_match=None if not prior else prior["from"]==source,
            phase=entered,seen_first=first,remaining=stop-t,cause=outcome if stop==until else "horizon",arrival=floor,
            result=group,seen=group!="unknown",last_error=q["error"]if q["error"] is not None and q["error"]>=0 else None,
            contact=q["ceiling"],changed=new_support,actor_changed=new_actor,different_edge=retarget,
            lost=lost,incomes=dict(events),hurt_before=diff(prior,q,"damageTaken"),hit_before=diff(prior,q,"output"),
            hurt=diff(q,r,"damageTaken"),hit=diff(q,r,"output"),
            prior_dash=None if not prior else any(rows[j]["mask"]&32 or rows[j]["evade"]for j in range(launched,t)),
            previous_contact=None if not prior else any(rows[j]["ceiling"]for j in range(launched,t)))


def enumerate_episodes(rows,n):
    total=Counter();once=[];through=-1
    for t,q in rows.items():
        if q["planStage"] in (3,4):
            total["raw"+str(q["planStage"])]+=1
        if q["ground"] and q["planStage"] in (3,4):
            total["on_ground"]+=1
    for t,q in rows.items():
        if t<=through or q["ground"]:continue
        a=rows.get(t-1)
        entered=cut(a,q)
        launched=t-1 if not entered and a["ground"] and a["actorReady"] and not a["inputLock"]and a["from"]>=0 else None
        start="tracked" if launched is not None else entered or "unknown_support"
        i=t;times=[];end="end"
        while i<n:
            current=rows[i]
            if current["ground"]:
                end="landed";break
            if current["planStage"] in (3,4):times.append(i)
            if i+1>=n:
                end="end";break
            end=cut(current,rows.get(i+1))
            if end:break
            i+=1
        through=i
        if not times:continue
        fail=[j for j in times if rows[j]["planStage"]==4]
        total["offers"]+=len(times)
        total["signals4"]+=len(fail)
        total["flights"]+=1
        total["repeated4"]+=max(0,len(fail)-1)
        chosen=fail[0] if fail else times[0]
        sample=measure(chosen,rows,i,end,launched,start,times[0])
        sample.update(checks=len(times),earlier=sum(v<chosen for v in times),first_air=t)
        once.append(sample)
    require(total["offers"]+total["on_ground"]==total["raw3"]+total["raw4"],"signal coverage")
    return dict(counts=dict(total),events=once)


def describe(items):
    values=[v["last_error"] for v in items if v["last_error"] is not None]
    periods=[v["remaining"] for v in items if v["seen"]]
    return dict(n=len(items),seen=len(periods),result=dict(Counter(v["result"]for v in items)),
          reasons=dict(Counter(v["cause"] for v in items)),origin=dict(Counter(v["phase"] for v in items)),
          stages=dict(Counter(v["can"]["cause"]for v in items)),style=dict(Counter(v["can"]["style"]for v in items)),
          horizon={str(k):sum(v["remaining"]>=k for v in items)for k in HORIZONS},
          consecutive={str(k):sum(v["available"]>=k for v in items)for k in HORIZONS},
          later_available=sum(v["released"] is not None for v in items),
          can_jump=sum(v["can"]["next_jump"]for v in items),can_dash=sum(v["can"]["possible_dash"] for v in items),
          known_duration=median(periods) if periods else None,
          median_error=median(values)if values else None,missing_error=len(items)-len(values),
          new_goal=sum(v["changed"] is not None for v in items),new_actor=sum(v["actor_changed"] is not None for v in items),
          affected=sum(bool(v["hurt"] and v["hurt"]>0) for v in items),
          earlier_hurt=sum(bool(v["hurt_before"]and v["hurt_before"]>0)for v in items),
          earlier_dash=sum(v["prior_dash"] is True for v in items),earlier_ceiling=sum(v["previous_contact"] is True for v in items),
          output=sum(bool(v["hit"]and v["hit"]>0) for v in items),
          other_input=sum(v["incomes"].get("non_trivial",0)>0 for v in items))


def aggregate(rows):
    items=[dict(q,sample=r["tag"])for r in rows for q in r["projection"]["events"]]
    total=Counter()
    for r in rows:total.update(r["projection"]["counts"])
    lost=[v for v in items if v["stage"]==4]
    failed=[v for v in lost if v["start"]is not None]
    retained=[v for v in items if v["start"]is not None and v["stage"]==3]
    accessible=[v for v in failed if v["available"]>=1]
    return dict(sessions=len(rows),signals=dict(total),all_failed=describe(lost),controlled=describe(failed),
            successful=describe(retained),actionable=describe(accessible),
            recoverable=describe([v for v in accessible if v["result"] not in ("edge","goal","unknown")]),
            same_origin=describe([v for v in failed if v["start_match"]]),
            other=describe([v for v in failed if not v["start_match"]]))
