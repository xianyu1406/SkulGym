"""Reconstruct complete bounded ground routes and find first divergence on the observed approach."""
from collections import Counter
import math
import struct

from jump_witness import require
from ranking_study import take, f32

HEADER=struct.Struct("<8sq3i")
CONTEXT=struct.Struct("<6i4f2i")
ARM=struct.Struct("<iiiBBBfiq10i")
LEG=struct.Struct("<3i2f6i5f")
PARAMS="source target ticks start final action branch second boost delay duration departure aim x cost lane".split()
FIELDS="mode work key complete boundary limit score depth elapsed attempts fragile tests extra changes insufficient starts count nominal selected".split()
START="order t room version start demand x y gx walk heading wall".split()


def decode_arm(src,mode,hz):
    data=dict(zip(FIELDS,take(src,ARM),strict=True))
    require(data["mode"]==mode and 0<=data["depth"]<=3 and 0<=data["work"]<=18000, "solver bounds")
    require(data["elapsed"]>=0 and all(data[k] in (0,1)for k in ("complete","limit","boundary")),"status")
    if not math.isfinite(data["score"]):
        require(data["score"]==math.inf and not data["depth"] and not data["complete"] and
                not data["boundary"] and data["key"]==-1,"invalid missing route")
        data["score"]=None
    else:
        require(data["score"]>=0,"negative route score")
    legs=[]
    for i in range(data["depth"]):
        leg=dict(zip(PARAMS,take(src,LEG),strict=True))
        require(all(math.isfinite(v)for v in leg.values()) and leg["duration"]>0 and
                leg["ticks"]>=leg["duration"] and leg["final"]==leg["x"],"arrival")
        if i:
            require(leg["start"]==legs[-1]["final"] and leg["source"]==legs[-1]["target"],"contact continuity")
        legs.append(leg)
    require(0<=data["insufficient"]<=data["fragile"]<=data["attempts"]<=12 and
            data["tests"]>=0 and data["extra"]>=0 and 0<=data["changes"]<=data["fragile"],"extra checks")
    if mode==0:
        require(data["tests"]==data["extra"]==data["attempts"]==0,"unmeasured control branch")
    if mode==2:
        require(data["work"]>=data["extra"],"unaccounted cost")
    data["total_work"]=data["work"]+(data["extra"] if mode==1 else 0)
    data["us"]=data.pop("elapsed")*1e6/hz
    data["legs"]=legs
    return data


def compare(x,y):
    a=x["legs"];b=y["legs"]
    aligned=bool(a and b and x["key"]>=0 and y["key"]>=0)
    first=bool(a and b and a[0]!=b[0])
    onward=bool(a and b and a[1:]!=b[1:])
    delta=sum(v["ticks"]for v in b)-sum(v["ticks"]for v in a) if a and b else None
    return dict(comparable=aligned,
        different_key=aligned and x["key"]!=y["key"],first=first,onward=onward,route=a!=b,
        support=bool(a and b and a[0]["target"]!=b[0]["target"]),depth=len(b)-len(a),
        chain=[q["target"]for q in a]!=[q["target"]for q in b],
        lost=bool(a and not b),added=bool(b and not a),solved=not x["complete"] and bool(y["complete"]),
        removed=bool(x["complete"])and not y["complete"],extra_exhaustion=bool(y["limit"] and not x["limit"]),
        walk=bool(a and b and a[0]["departure"]!=b[0]["departure"]),
        second=bool(a and b and a[0]["second"]!=b[0]["second"]),
        boost=bool(a and b and a[0]["boost"]!=b[0]["boost"]),
        key_work=y["work"]-x["work"],new_total=y["total_work"]-x["total_work"],span_change=delta,
        same_depth_span=delta if a and len(a)==len(b) else None,
        score_change=None if x["score"] is None or y["score"]is None else y["score"]-x["score"])


def read_budget(path,comparison,choices):
    plans=[]
    with path.open("rb")as h:
        tag,hz,n,whole,missing=take(h,HEADER)
        require(tag==b"SGBOUND1" and hz>0 and not missing and n==whole==len(comparison)==len(choices),"measurement")
        for baseline,raw in zip(comparison,choices,strict=True):
            p=dict(zip(START,take(h,CONTEXT),strict=True))
            require([p[k]for k in START[:6]]==[baseline[k]for k in START[:6]]and
                     [p[k]for k in ("x","y","gx")]==baseline["pose"] and 0<p["walk"]<10,"same query")
            arms=[decode_arm(h,j,hz)for j in range(3)]
            base,overlay,live=arms
            a=baseline["acts"][0]
            require(all(a[k]==base[k]for k in ("work","depth","score","boundary","complete","limit","key")),"bit-level base")
            if a["valid"]:
                require(base["legs"] and all(base["legs"][0][k]==a[k]for k in PARAMS if k not in ("ticks","start","final")),
                        "same movement")
            else:
                require(not base["legs"],"missing movement")
            for q in arms:
                if q["legs"]:
                    require(q["legs"][0]["source"]==p["start"]and q["legs"][0]["start"]==p["x"],"starting pose")
                if q["complete"]:
                    require(q["legs"] and q["legs"][-1]["target"]==p["demand"],"full arrival")
            require(raw["t"]==p["t"] and raw["index"]==p["order"],"ranking time")
            match=None
            if raw["entered"]and overlay["legs"] and a["valid"]:
                first=overlay["legs"][0]
                if (first["source"],first["target"],first["branch"])==(a["source"],a["target"],a["branch"]):
                    winner=raw["motion_trial"]["reranked"]
                    match=all(first[k]==winner[k]for k in PARAMS if k not in ("ticks","start","final","cost"))
            p.update(replay=match,selected=raw["entered"]and raw["stress"]["change"],
                     arms=arms,measured=compare(base,live),shadow=compare(base,overlay),difference=compare(overlay,live))
            plans.append(p)
        require(not h.read(1),"unread data")
    return plans


def effective(first,pose,walk):
    diff=f32(f32(first["departure"])-f32(float(pose["x"])))
    band=max(f32(.06),f32(walk*f32(.66)))
    if abs(diff)>band:
        if pose["left" if diff<0 else "right"]=="1":
            return "wall",-1
        return "walk",1 if diff<0 else 2
    if first["action"]!=1:
        return "unknown",-1
    delta=f32(f32(first["aim"])-f32(float(pose["x"])))
    key=16
    if first["delay"]<=0 and abs(delta)>f32(f32(.54)*walk):
        key|=1 if delta<0 else 2
    return "launch",key


def prefix(record,frames,next_time):
    base,_,live=record["arms"]
    start=record["t"]
    info=dict(t=start,change=None,duration=0)
    if not base["legs"] or not live["legs"]:
        return dict(info,why="no_legs")
    a=base["legs"][0];b=live["legs"][0]
    if a["action"]!=1 or b["action"]!=1:
        return dict(info,why="not_both_jumps")
    first=frames.get(start)
    if first is None:
        return dict(info,why="missing")
    previous=None
    for j in range(36):
        t=start+j
        r=frames.get(t)
        if t>=next_time:
            return dict(info,why="recomputed")
        if r is None:
            return dict(info,why="missing")
        if first["head"]!=r["head"] or int(r["room"])!=record["room"] or int(r["version"])!=record["version"]:
            return dict(info,why="context")
        if previous is not None and previous["mask"]!=r["held"]:
            return dict(info,why="readback")
        if r["inputLock"]!="0" or r["actorReady"]!="1" or r["sampled"]!="262143" or r["evade"]!="0":
            return dict(info,why="state")
        if r["ground"]!="1" or int(r["from"])!=record["start"]:
            return dict(info,why="off_origin")
        if (r["requested"]!="1" or int(r["to"])!=record["demand"] or abs(float(r["goalX"])-record["gx"])>.75
             or abs(float(r["width"])-float(first["width"]))>.05 or abs(float(r["height"])-float(first["height"]))>.08):
            return dict(info,why="different_goal")
        if int(r["battleActor"])!=int(first["battleActor"]) and (int(r["battleActor"]) or int(first["battleActor"])):
            return dict(info,why="actor")
        x,old=effective(a,r,record["walk"])
        y,new=effective(b,r,record["walk"])
        if min(old,new)<0:
            return dict(info,why="wall_or_unknown")
        actual=int(r["mask"])
        if (actual&59)!=old:
            return dict(info,why="control")
        info["duration"]=j+1
        if old!=new:
            info.update(change=t,prior=old,proposed=new,at=j,held=bool(int(r["held"])&16),
                        approach=x,instead=y,has_other=bool(actual&~59))
            return dict(info,why="difference")
        if x!="walk" or y!="walk":
            return dict(info,why="both_take_off")
        previous=r
    return dict(info,why="refresh")


def scores(entries):
    clocks=[]
    for index in range(3):
        group=[v["arms"][index]for v in entries]
        statistics={k:sum(q[k]for q in group)for k in ("work","extra","total_work","limit","depth","complete","attempts",
                    "tests","fragile","insufficient","changes")}
        clocks.append(dict(statistics,valid=sum(bool(v["legs"])for v in group),microseconds=math.fsum(v["us"]for v in group),
                 maximum=max([v["total_work"]for v in group],default=0)))
    comparisons={}
    for tag in ("measured","shadow","difference"):
        values=[v[tag]for v in entries]
        if not values:
            comparisons[tag]={}
            continue
        comparisons[tag]={k:sum(x[k] for x in values)for k,v in values[0].items() if type(v) is bool}
        for field in ("key_work","new_total","span_change","same_depth_span","score_change"):
            metrics=[v[field]for v in values if v[field]is not None]
            comparisons[tag][field]=dict(n=len(metrics),sum=math.fsum(metrics),
                    lower=sum(x<0 for x in metrics),higher=sum(x>0 for x in metrics))
    approach=[v["approach"]for v in entries if "approach" in v]
    return dict(n=len(entries),modes=clocks,changes=comparisons,compared=sum(r["replay"]is not None for r in entries),
      matches=sum(r["replay"]is True for r in entries),nominal_changes=sum(r["selected"]for r in entries),
      approach=dict(Counter(v["why"]for v in approach)),earliest=[v for v in approach if v["change"]is not None])
