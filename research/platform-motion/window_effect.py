"""Analyze delayed jump opportunities by assigned arm, including missed responses."""
from __future__ import annotations

from collections import Counter,defaultdict
from statistics import fmean
import math
from air_handover import read_table
from post_input import stage_inputs
from jump_witness import rise,flag,difference,require,separation
from threat_stream import stream
from joint_evidence import distribution

PRIOR=.45


def credits(events,frames):
    total=0.
    out=defaultdict(list)
    for seq,row in enumerate(events,1):
        t=int(row["tick"]);a=float(row["amount"])
        require(seq==int(row["seq"])and -1<=t<len(frames)and math.isfinite(a),"impact identity")
        total+=a
        require(math.isclose(total,float(row["credited"]),rel_tol=1.e-6,abs_tol=1.e-4),"cumulative credit")
        if t<0:continue
        r=frames[t]
        require(r["room"]==int(row["room"])and r["key"]==int(row["key"]),"impact control")
        target=int(row["victim"])
        if target and a>0:out[t].append((target,a))
    return out


def outcome(frames,start,target,values,ending,horizon):
    base=frames[start]
    strike=opponent=0.
    first=switch=retry=contact=leave=death=event=lost=None
    attacks=dashes=roof=wall=0
    observed=0
    activation={}
    last=base
    before=base["room"];retained=True
    reason="complete"
    for lag in range(1,horizon+1):
        pos=start+lag-1
        if pos>=len(frames):
            reason=ending["status"] if ending["status"] in ("death","victory")else "incomplete"
            break
        a=frames[pos]
        if a["sampled"]!=262143:
            reason="input_gap";break
        b=frames[pos+1]if pos+1<len(frames)else None
        if b is not None and (b["held"]!=a["key"] or b["sampled"]!=262143):
            reason="readback";break
        if b is None and ending["status"]not in ("death","victory"):
            reason="incomplete";break
        last=ending["end"] if b is None else b
        observed=lag
        for victim,amount in values.get(pos,()):
            strike+=amount
            if not leave and a["room"]==before and victim==target:
                opponent+=amount
                if first is None:first=lag
        if lag==1 and b is not None and not separation(base,b):
            activation=difference(b,base)
        if lag>1 and retry is None and rise(a):retry=lag-1
        attacks+=int(bool(a["key"]&448))
        dashes+=int(bool(a["key"]&32 and not a["held"]&32))
        if last["room"]!=before and leave is None:leave=lag
        if last["hp"]<=0 and death is None:death=lag
        if b is not None and not leave:
            if event is None and difference(b,a):event=lag
            if lost is None and target not in b["present"]:lost=lag;retained=False
            if switch is None and b["fight"] and b["actor"]!=target:switch=lag
            roof+=int(b["roof"]);wall+=int(b["wall"])
            if contact is None and flag(b,"ground")and not flag(a,"ground")and b["form"]==base["form"]:
                contact=dict(t=lag,support=b["floor"],same_geometry=b["version"]==base["version"])
        if b is None:
            reason=ending["status"]
            break
    valid=reason in ("complete","death","victory")
    return dict(observed=observed,complete=valid,reason=reason,activation=activation,retry=retry,
         retained=bool(retained and leave is None),target_lost=lost,changed=switch,
         first=first,hit=int(first is not None)if valid else None,capped=(first or horizon+1)if valid else None,
         any_damage=strike,target_damage=opponent,attacks=attacks,dashes=dashes,ceiling=roof,wall=wall,
         ground=contact,first_event=event,out=leave,death=death,health_change=float(last["hp"])-base["hp"],
         harm=float(last["taken"])-base["taken"],rooms=last["room"]-before)


def assigned(play,meta):
    frames=stage_inputs(play)
    for r,q in zip(frames,stream(play/"threat-inputs.bin",{}),strict=True):
        require(r["t"]==q["t"],"presence linkage")
        r["present"]={e[0]for e in q["enemy"]}
    values=credits(read_table(play/"impacts.tsv"),frames)
    cases=[]
    for event in meta["joint"]["pursuit"]["events"]:
        if not event["used"]:continue
        t=event["t"];a=frames[t]
        require(event["allowed"]and event["clear"]and event["normal"]and event["unchanged"],"scope")
        require(a["actor"] and a["actor"]in a["present"]and a["fight"]and a["key"]==event["issued"],"current target")
        require(event["arm"]in (0,1)and event["number"]==len(cases)and
                (not cases or t-cases[-1]["t"]>=120),"allocation order")
        m=event["proposal"]
        require(m["suggested"]and event["unmodified"]&~3==0,"proposal")
        require(a["key"]==(m["key"] if event["arm"]else event["unmodified"]),"fidelity")
        before=frames[event["origin"]]
        require(before["actor"]==a["actor"]and before["room"]==a["room"]and before["form"]==a["form"],"identity")
        z=dict(tag=meta["tag"],t=t,room=a["room"],actor=a["actor"],form=a["form"],index=len(cases),
               kind=event["kind"],arm=event["arm"],input=event["unmodified"],actual=event["issued"],delay=event["age"],
               margin=m["advance"],model_floor=m["support"],predicted_min=m["first"],predicted_max=m["last"])
        for key,n in (("short",22),("extended",120)):
            z[key]=outcome(frames,t,z["actor"],values,meta,n)
        z["activated"]=int(z["short"]["activation"].get(("","ground_jump","air_jump","drop")[z["kind"]],0)==1)
        z["correct_assignment"]=bool(event["arm"])==bool(z["actual"]&16)
        cases.append(z)
    summary=meta["joint"]["pursuit"]["timing"]["entries"]
    require(sum(z["arm"]for z in cases)==summary["changes"] and len(cases)==summary["allocations"],"arm totals")
    return cases


def moment(rows):
    n=len(rows)
    out=dict(n=n,armed=sum(v["activated"]for v in rows),retry=distribution([v["short"]["retry"]for v in rows if v["short"]["retry"]is not None]))
    for key in ("short","extended"):
        data=[r[key]for r in rows if r[key]["complete"]]
        sums={k:sum(float(z[k])for z in data)for k in ("target_damage","any_damage","attacks","dashes","ceiling","wall","harm","rooms","health_change")}
        out[key]=dict(n=len(data),censored=n-len(data),hits=sum(v["hit"]for v in data),
               mean_capped=fmean(v["capped"] for v in data)if data else None,dead=sum(v["death"]is not None for v in data),
               left=sum(v["out"]is not None for v in data),changed=sum(v["changed"]is not None for v in data),totals=sums,
               mean={k:v/len(data)if data else None for k,v in sums.items()})
    return out


def effect(rows):
    a=[r for r in rows if r["arm"]==1];b=[r for r in rows if r["arm"]==0]
    both=[r for r in rows if r["short"]["complete"]]
    active=[v["short"]["hit"]for v in a if v["short"]["complete"]]
    passive=[v["short"]["hit"]for v in b if v["short"]["complete"]]
    return dict(n=len(rows),actual=moment(a),control=moment(b),observed=len(both),
             difference=fmean(active)-fmean(passive) if active and passive else None,
             centered=fmean(2*(2*r["arm"]-1)*(r["short"]["hit"]-PRIOR)for r in both)if both else None)


def grouped(episodes):
    cases=sum((e["allocations"]for e in episodes),[])
    rows={}
    for e in episodes:rows.setdefault(e["source"],[]).extend(e["allocations"])
    return dict(overall=effect(cases),by_start={k:effect(v)for k,v in rows.items()},
          without={k:effect([r for x,g in rows.items()if x!=k for r in g])for k in rows},
          windows=len({(z["tag"],z["room"],z["actor"]) for z in cases}),
          eligible=sum(e["eligible"]for e in episodes),zero=sum(not e["allocations"]for e in episodes),n=len(episodes))
