"""Join whole use-key episodes to native calls and visible state changes, without causal relabeling."""
from __future__ import annotations

from bisect import bisect_left
from collections import Counter
import gzip
import json
import math
import struct

from air_handover import read_table, digest, FULL
from action_outcomes import require

USE=2048
FIELDS=("bones","gold","hp","shield","quartz","items","objects")


def ranges(keys):
    start=None
    for t,key in enumerate(keys):
        if key&USE:
            if start is None:start=t
        elif start is not None:
            yield start,t
            start=None
    if start is not None:yield start,len(keys)


def observed(states,t,mask):
    return t+1<len(states)and int(states[t+1]["sampled"])==FULL and int(states[t+1]["held"])==mask


def changes(states,t,stop):
    values={k:float(states[t][k])for k in FIELDS}
    records={}
    for j in range(t+1,stop):
        a=states[j]
        if int(a["sampled"])!=FULL:continue
        for k in values:
            now=float(a[k])
            require(math.isfinite(now),"finite resources")
            if now!=values[k]:
                records.setdefault(k,[]).append([j,values[k],now])
                values[k]=now
    return records


def inventory(world,who,t,stop):
    frames=sorted(world)
    subset=frames[bisect_left(frames,t):bisect_left(frames,stop)]
    found=lost=appeared=None
    original=world.get(t)
    for tick in subset:
        visible=world[tick]
        if who and found is None and who in visible:found=tick
        if found is not None and lost is None and who not in visible:lost=tick
        if original is not None and appeared is None and visible-original:appeared=tick
    return dict(first_seen=found,first_missing=lost,first_new=appeared,samples=len(subset))


def describe(states,keys,world,presses,receipts=None,extra=120):
    require(extra>0 and len(states)==len(keys),"length")
    spans=list(ranges(keys))
    require([t for t,end in spans]==[k["t"]for k in presses],"all rising edges")
    native={x["t"]:x for x in receipts["links"]}if receipts is not None else {}
    events=receipts["objects"]if receipts is not None else []
    if receipts is not None:require(list(native)==[t for t,end in spans],"native order")
    result=[]
    for i,(t,e)in enumerate(spans):
        row=states[t];room=int(row["room"]);who=int(row["focus"]);claim=presses[i]
        require(claim["focus"]==who and room==claim["room"]and int(row["mask"])==keys[t],"initial state")
        limit=spans[i+1][0]if i+1<len(spans)else len(states)
        end=min(e+extra+1,limit)
        stop=next((j for j in range(t+1,end)if int(states[j]["room"])!=room),end)
        bound=("room"if stop<end else "next"if end==limit and limit<len(states)else "end"if end==len(states)else "complete")
        window=min(e,stop)
        gaps=[j for j in range(t,window)if not observed(states,j,keys[j])]
        release=observed(states,e,keys[e]) if e+1<stop else None
        switched=next((j for j in range(t+1,window)if int(states[j]["focus"])not in (0,who)),None)
        loss=next((j for j in range(t+1,stop)if int(states[j]["focus"])!=who),None)
        dialog=next((j for j in range(t+1,stop)if states[j]["dialogue"]=="1"and states[j-1]["dialogue"]=="0"),None)
        earlier=native.get(t)
        if earlier:
            require(earlier["object"]==who and earlier["room"]==room,"old identity")
        calls=[[x["t"],x["method"]] for x in events if who and x["active"] and x["room"]==room and x["object"]==who and t<=x["t"]<stop]
        later=[v for v in calls if earlier and v[0]>=t+earlier["horizon"]]
        z=changes(states,t,stop)
        deltas={k:sum(last-first for _,first,last in values)for k,values in z.items()}
        result.append(dict(t=t,room=room,object=who,kind=row["name"].split("/")[0],mode=row["mode"],
            original=earlier["status"]if earlier else "unmeasured",old_end=t+earlier["horizon"]if earlier else None,
            next_press=limit if limit<len(states)else None,pressed=e-t,channel="hold"if e-t>1 else "tap",
            stop=stop,bound=bound,reads_missing=gaps,entire=not gaps and window==e,release=release,
            changed_while_held=switched,left=loss,dialogue=dialog,calls=calls,late_calls=later,
            inventory=inventory(world,who,t,stop),changes=z,net=deltas))
    return result


def totals(rows):
    return dict(n=len(rows),old=dict(Counter(x["original"]for x in rows)),boundaries=dict(Counter(x["bound"]for x in rows)),
        holds=sum(x["channel"]=="hold" for x in rows),readback=sum(x["entire"]for x in rows),
        released=sum(x["release"]is True for x in rows),late=sum(bool(x["late_calls"])for x in rows),
        different_while_held=sum(x["changed_while_held"]is not None for x in rows),
        dialogue=sum(x["dialogue"]is not None for x in rows),missing_object=sum(x["inventory"]["first_missing"]is not None for x in rows),
        new_object=sum(x["inventory"]["first_new"]is not None for x in rows),more_bones=sum(x["net"].get("bones",0)>0 for x in rows))


def measure(folder,audit):
    states=list(read_table(folder/"outcomes.tsv"))
    keys=[v[0]for v in struct.iter_unpack("<I",(folder/"actions.bin").read_bytes())]
    require(audit["controls"]==len(states)==len(keys),"episode")
    require(all(int(r["tick"])==t and int(r["mask"])==keys[t]for t,r in enumerate(states)),"input binding")
    world={}
    with gzip.open(folder/"states.jsonl.gz","rb")as f:
        for payload in map(json.loads,f):
            t=int(payload["frame"])
            if t>=len(states) or "objectIds"not in payload or payload["objectIds"] is None:continue
            if payload["room"]!=int(states[t]["room"]):continue
            values=set(payload["objectIds"])
            if len(values)==int(states[t]["objects"]):world[t]=values
    out=describe(states,keys,world,audit["outcome"]["interaction"]["rising"],audit.get("interactions"))
    files=["outcomes.tsv","actions.bin","states.jsonl.gz"]
    if "interactions"in audit:files.append("hand-events.tsv")
    return dict(rows=out,all=totals(out),files={k:digest(folder/k)for k in files},
        taps=totals([x for x in out if x["channel"]=="tap"]),holds=totals([x for x in out if x["channel"]=="hold"]))
