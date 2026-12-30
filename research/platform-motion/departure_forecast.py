"""Evaluate separate contact paths: intended, actual start, and later controls.
The reported forecast always stops at the first simulated support.
"""
from __future__ import annotations

import struct
import math
import io
import statistics
from collections import Counter

from air_handover import read_table
from jump_witness import require, binary, flag, rise, difference
from observation_packets import MOVEMENT
from ranking_study import take

POSITION=struct.Struct("<5fiiBB")
DATA=struct.Struct("<ii3fBB")
CASE=struct.Struct("<4i")


def observed(play):
    frames={int(v["tick"]):v for v in read_table(play/"steering.tsv")}
    issued=list(read_table(play/"key-stages.tsv"))
    outcomes=list(read_table(play/"outcomes.tsv"))
    calls={}
    for row in read_table(play/"guide-commands.tsv"):
        t=int(row["tick"])
        v={k:int(z) for k,z in row.items()}
        require(t not in calls or calls[t]==v,"incompatible repeated control")
        calls[t]=v
    counters=list(binary(play/"jump-events.bin",{}))
    require(len(issued)==len(outcomes)==len(counters)==24000,"complete chain")
    return dict(states=frames,stages=issued,orders=calls,outcomes=outcomes,jumps=counters)


def pose(r):
    values=[float(r[k]) for k in ("x","y","vy","width","height")]
    require(all(math.isfinite(v)for v in values) and r["ground"] in ("0","1") and r["dash"] in ("0","1"),"state")
    return POSITION.pack(*values,int(r["facing"]),int(r["air"]),int(r["ground"]),int(r["dash"]))


def encode(ground,traces,context):
    payload=io.BytesIO()
    payload.write(b"SGTAKE01")
    payload.write(struct.pack("<i",len(ground)))
    payload.write(ground)
    payload.write(struct.pack("<i",len(traces)))
    for q in traces:
        start=q["t"]
        n=q["trajectory"]["count"]
        first=context["states"][start]
        require(start>=q["origin"] and start-q["origin"]<36 and 0<n<=120 and first["ground"]=="1" and
                int(first["from"])==q["first"]["source"],"recorded takeoff")
        payload.write(CASE.pack(q["index"],q["origin"],start,n))
        for k in range(n):
            t=start+k
            r=context["states"][t]
            button=int(r["mask"])
            require(button==context["jumps"][t]["key"]==int(context["stages"][t]["issued"])==
                    int(context["outcomes"][t]["mask"])==q["trajectory"]["steps"][k]["key"]and
                    context["jumps"][t+1]["held"]==button,"issued and sampled")
            payload.write(pose(r))
            payload.write(struct.pack("<i",button&MOVEMENT))
    return payload.getvalue()


def read_path(source):
    n,=take(source,struct.Struct("<i"))
    require(1<=n<=120,"flight length")
    rows=[]
    for i in range(n):
        key,floor,x,y,speed,cap,wall=take(source,DATA)
        require(not key&~MOVEMENT and key&3!=3 and all(math.isfinite(k)for k in (x,y,speed)) and
                floor>=-1 and cap in (0,1)and wall in (0,1),"flight values")
        require(floor<0 or i==n-1,"first contact termination")
        rows.append(dict(key=key,support=floor,x=x,y=y,speed=speed,ceiling=cap,wall=wall))
    return rows


def decode(source,traces):
    require(source.read(8)==b"SGAIR001" and take(source,struct.Struct("<i"))[0]==len(traces),"result count")
    results=[]
    for q in traces:
        index,t,n=take(source,struct.Struct("<iii"))
        require(index==q["index"] and t==q["t"] and n==q["trajectory"]["count"],"record ordering")
        nominal,departure,commands=[read_path(source)for _ in range(3)]
        stored=q["first"]
        require(len(nominal)==stored["duration"] and nominal[-1]["support"]==stored["target"] and
                nominal[-1]["x"]==stored["x"],"native candidate reproduction")
        require(len(commands)<=n and (len(commands)==n or commands[-1]["support"]>=0) and
                all(x["key"]==q["trajectory"]["steps"][j]["key"]&MOVEMENT for j,x in enumerate(commands)),
                "actual controls only")
        shadow=list(take(source,struct.Struct("<%di"%n)))
        require(all((m&~MOVEMENT)==0 and m&3!=3 for m in shadow),"valid planned key")
        results.append(dict(nominal=nominal,departure=departure,commands=commands,shadow=shadow))
    require(not source.read(1),"excess output")
    return results


def matched_path(control,trace,target,context):
    t=control["t"];n=control["trajectory"]["count"]
    landed=trace[-1]["support"]
    real=control["trajectory"]["land"]
    observed=real is not None and real>=0
    current=0;first_key=None;error=None;ceiling=None;residual=[]
    for j,v in enumerate(trace[:n]):
        actual=context["states"][t+j]
        key=int(actual["mask"])&MOVEMENT
        if first_key is None and v["key"]!=key:
            first_key=j
        if first_key is None:
            current+=1
        post=context["states"][t+j+1]
        e=math.hypot(v["x"]-float(post["x"]),v["y"]-float(post["y"]))
        residual.append(e)
        if error is None and e>.12:
            error=j+1
        if ceiling is None and v["ceiling"]:
            ceiling=j+1
    complete=int(landed>=0)
    return dict(target=bool(complete and landed==target),duration=len(trace),floor=landed,complete=bool(complete),
        visible=observed,correct=bool(observed and landed==real),
        timely=bool(observed and landed==real and abs(len(trace)-n)<=3),matched=current,
        first_key=first_key,first_error=error,pre_difference=bool(error is not None and error<=current),
        ceiling=ceiling,first_contact_x=trace[-1]["x"] if complete else None,
        observed_dx=trace[-1]["x"]-float(context["states"][t+n]["x"]) if complete and observed else None,
        min_length=min(n,len(trace)),first_residual=residual[0],max_residual=max(residual),
        below_twelve=sum(v<=.12 for v in residual))


def chronology(q,model,context):
    source=q["first"]["source"];target=q["first"]["target"]
    state=context["states"]
    t=q["t"];n=q["trajectory"]["count"];first=state[t]
    actual=q["trajectory"]["land"]
    events={};counts=Counter();notes={}
    def add(name,k,item=None):
        if name not in events:
            events[name]=k
            if item is not None:notes[name]=item
        counts[name]+=1
    original=int(first["to"])
    for j in range(n):
        k=t+j;r=state[k];later=state[k+1]
        issued=int(r["mask"]);move=issued&MOVEMENT
        thought=model["shadow"][j]
        call=context["orders"].get(k)
        stages=context["stages"][k]
        require(issued==int(stages["issued"])==int(context["outcomes"][k]["mask"])and
                int(later["held"])==issued,"chronology")
        if issued&~MOVEMENT:add("non_motion",j,issued)
        if issued&32:add("dash_command",j)
        if r["evade"]=="1" or r["action"]=="Dash":add("dash_state",j)
        if r["action"]:add("activity",j,r["action"])
        if r["action"] not in ("","Jump","DoubleJump","Idle","Fall","Move"):add("other_action",j,r["action"])
        if int(r["to"])!=original and r["requested"]=="1":
            add("changed_target",j,int(r["to"]))
        if r["requested"]=="0":add("no_request",j)
        if r["ceiling"]=="0" and later["ceiling"]=="1":add("ceiling",j+1)
        if float(later["damageTaken"])>float(r["damageTaken"]):add("hurt",j+1)
        if r["left"]=="1"or r["right"]=="1":add("wall",j)
        if int(stages["core"])&MOVEMENT!=move:add("after_core",j)
        if thought!=move:add("changed_input",j,[thought,move])
        if call is None:
            add("no_guide",j)
        elif (call["source"],call["target"],call["op"])!=(source,target,1) or call["age"]!=j:
            add("different_guide",j)
        else:
            require(call["after"]==int(r["proposedMask"]),"guide identity")
            if call["raw"]!=thought:add("updated_plan_or_pose",j,[thought,call["raw"]])
            if call["after"]!=call["raw"]:add("gated",j,[call["raw"],call["after"]])
            if call["after"]!=move:add("after_guide",j,[call["after"],move])
        if int(r["planStage"])in (3,4):
            add("repair" if int(r["planStage"])==3 else "repair_failed",j)
    paths={key:matched_path(q,model[key],target,context)for key in ("nominal","departure","commands")}
    first_change=paths["departure"]["first_key"]
    hit_context=any(k in events for k in ("non_motion","dash_state","other_action","hurt","dash_command"))
    return dict(t=t,index=q["index"],room=q["identity"]["room"],source=source,target=target,planned=original,
          head=first["head"],goal_change="changed_target"in events,actual=actual,
          known=actual is not None and actual>=0,matched=actual==target,step_count=n,stopped=q["trajectory"]["stop"],
          events=events,observations=dict(counts),first=notes,paths=paths,
          touched=hit_context,changed=first_change is not None,
          initial_x=float(first["x"])-q["first"]["departure"],
          initial_y=float(first["y"])-q["identity"]["y"],duration=q["first"]["duration"],
          lag=q["waiting"],delta=float(state[t+n]["damageTaken"])-float(first["damageTaken"]))


def table(rows):
    stats={}
    for key in ("nominal","departure","commands"):
        data=[r["paths"][key] for r in rows]
        scored=[q for q in data if q["visible"]]
        stats[key]=dict(n=len(scored),known=sum(q["complete"]for q in scored),right=sum(q["correct"]for q in scored),
              timely=sum(q["timely"]for q in scored),early_input_error=sum(q["pre_difference"]for q in scored),
              matched_6=sum(q["matched"]>=6 for q in scored),
              matched_12=sum(q["matched"]>=12 for q in scored),
              landing_dx=statistics.median([abs(q["observed_dx"])for q in scored if q["observed_dx"]is not None])
                 if any(q["observed_dx"]is not None for q in scored) else None)
    outcomes=Counter((int(q["paths"]["departure"]["correct"]),int(q["paths"]["commands"]["correct"]))
                      for q in rows if q["known"])
    return dict(n=len(rows),touch=sum(q["known"]for q in rows),right=sum(q["matched"]for q in rows),
          arrival=dict(Counter(q["stopped"]for q in rows)),divergence=sum(q["changed"]for q in rows),
          timing=dict(Counter(k for q in rows for k in q["events"])),results=stats,
          paired={"%d%d"%key:v for key,v in outcomes.items()},
          end_error=sum(q["delta"] for q in rows),
          gap=statistics.median([r["lag"]for r in rows]) if rows else None)


def report(rows):
    return dict(total=table(rows),stable=table([r for r in rows if not r["touched"]]),
          other=table([r for r in rows if r["touched"]]),
          common=table([r for r in rows if not r["changed"]]),later=table([r for r in rows if r["changed"]]),
          wrong=table([r for r in rows if r["known"]and not r["matched"]]),
          held=table([r for r in rows if not r["known"]]))
