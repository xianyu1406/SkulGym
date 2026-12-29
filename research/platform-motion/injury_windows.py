"""Sample by realized harm first. No condition on surviving the next observations."""
from __future__ import annotations
from collections import Counter
import json
import math
from air_handover import read_table,digest
from movement_inputs import inputs


def check(x,reason):
    if not x:raise ValueError(reason)


def effects(states,final):
    n=len(states)
    check(n>0 and final["frame"]==n,"terminal state")
    for tick,current in enumerate(states,1):
        after=final if tick==n else states[tick]
        delta=after["taken"]-current["taken"]
        check(math.isfinite(delta),"damage accounting")
        if not delta:continue
        yield dict(t=tick,change=delta,hp=after["hp"],room=current["room"],version=current["version"],
            death=after["hp"]<=0,terminal=tick==n)


def overlap(values,age):
    return any(max(1,age-2)<=stamp<=age for stamp in values)


def coverage(event,history,markers,span,minimum=1):
    d=event["t"]
    check(1<=minimum<=span<=22,"horizon")
    previous=list(range(d-minimum,max(-1,d-span-1),-1))
    eligible=[]
    for tick in previous:
        r=history.get(tick)
        if r is None:continue
        check(r["t"]==tick,"timeline")
        if r["room"]!=event["room"]or r["version"]!=event["version"]:continue
        # An endpoint state can be in another room or past a terminal
        # boundary. Do not require the body after injury for eligibility.
        if r["age"]>=d-tick-1:eligible.append((r,d-tick))
    classes=[markers.get(t)for t in previous if t%6==0]
    reason=next((v for v in classes if v is not None),"no_cadence_point")
    known=[(r,i)for r,i in eligible if r["threats"]]
    visible=[(r,i)for r,i in known if r["visible"]>=i]
    found={k:any(overlap(r[k],i)for r,i in visible)for k in ("actual","spatial","calibrated","default")}
    code=("no_sample"if not eligible else "no_dynamic"if not known else "lost_body"if not visible else
          "timed"if found["actual"]else "wrong_time"if found["spatial"]else "no_overlap")
    return dict(outcome=code,latest=reason,count=len(eligible),tracked=len(known),body=len(visible),**found,
        earliest=max([i for r,i in eligible]or[0]),latest_danger=min([i for r,i in known]or[0]))


def run(states,final,history,markers):
    raw=list(effects(states,final))
    drops=[e for e in raw if e["change"]>0]
    reset=[e for e in raw if e["change"]<0]
    prev=-2
    for e in drops:
        e["first"]=e["t"]!=prev+1;prev=e["t"]
        for steps,early in [(6,1),(9,1),(22,1),(22,3)]:
            key=str(steps)if early==1 else "early"
            e[key]=coverage(e,history,markers,steps,early)
    net=sum(r["change"]for r in raw)
    check(math.isclose(net,final["taken"]-states[0]["taken"],abs_tol=1e-4),"damage mismatch")
    return dict(events=drops,reset=reset,net=net)


def summary(samples):
    out=dict(n=len(samples),episodes_of_increase=sum(x["first"]for x in samples),
       gross=sum(x["change"]for x in samples),last=sum(x["terminal"]for x in samples),fatal=sum(x["death"]for x in samples))
    for key in ("6","9","22","early"):
        cases=Counter(x[key]["outcome"]for x in samples)
        out[key]=dict(status=dict(cases),possible=sum(x[key]["count"]>0 for x in samples),
            indication=sum(x[key]["tracked"]>0 for x in samples),followed=sum(x[key]["body"]>0 for x in samples),
            latest=dict(Counter(x[key]["latest"]for x in samples if x[key]["outcome"]=="no_sample")),
            loss={k:sum(x["change"]for x in samples if x[key]["outcome"]==k)for k in cases},
            **{k:sum(x[key][k]for x in samples)for k in ("actual","spatial","calibrated","default")})
    return out


def measure(play,project):
    states=inputs(play)
    positions=json.loads(project.read_bytes())
    for name in ("actions.bin","steering.tsv","joint-inputs.bin","outcomes.tsv"):
        check(positions["bindings"][name]==digest(play/name),"binding")
    final=json.loads((play/"episode.json").read_bytes())["end"]
    events=positions["events"]
    history={x["t"]:x for x in events}
    log=list(read_table(play/"joint-coverage.tsv"))
    check(len(log)==len(states)and all(int(q["tick"])==j for j,q in enumerate(log)),"every control")
    check(set(history)=={int(q["tick"])for q in log if q["capture"]=="1"}and len(history)==len(events),"visibility")
    data=run(states,final,history,{int(x["tick"]):x["reason"]for x in log})
    data.update(summary=summary(data["events"]),files={p.name:digest(p)for p in (play/"episode.json",play/"joint-coverage.tsv",project)})
    return data
