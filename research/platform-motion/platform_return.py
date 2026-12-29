"""Measure the first departure and a complete multi-platform return before the original goal."""
from __future__ import annotations
from collections import Counter
import hashlib
import json
import struct
from air_handover import read_table,digest,FULL


def require(ok,message):
    if not ok:raise ValueError(message)


def vector(r):
    require(r["shape"]in ("segment","bounds","spike","spring"),"shape type")
    short=r["shape"]=="spring"
    if short:require(r["d"]=="","spring width")
    columns="abc" if short else "abcd"
    return (r["shape"],*(round(float(r[x]),3)for x in columns))


def shape_at(folder,wanted):
    signs={k:[]for k in wanted}
    for r in read_table(folder/"graph.tsv"):
        k=int(r["room"]),int(r["version"])
        if k in wanted and r["kind"]=="ground":
            signs[k].append(("platform",int(r["id"]),*(round(float(r[x]),3)for x in ("left","right","y")),int(r["flags"])))
    for r in read_table(folder/"geometry.tsv"):
        k=int(r["room"]),int(r["version"])
        if k in wanted:
            signs[k].append(vector(r))
    return {k:hashlib.sha256(json.dumps(sorted(v),separators=(",",":")).encode()).hexdigest()
            for k,v in signs.items()if any(a[0]=="platform"for a in v)}


def state(r):
    return dict(t=int(r["tick"]),room=int(r["room"]),version=int(r["version"]),form=r["head"],
      x=float(r["x"]),y=float(r["y"]),vx=float(r["vx"]),vy=float(r["vy"]),height=float(r["height"]),width=float(r["width"]),
      ground=r["ground"]=="1",deck=int(r["from"]),requested=r["requested"]=="1",goal=int(r["to"]),
      wall=r["left"]=="1"or r["right"]=="1",top=r["ceiling"]=="1",ready=r["actorReady"]=="1"and r["inputLock"]=="0"and int(r["sampled"])==FULL,
      issued=int(r["mask"]),held=int(r["held"]),damage=float(r["damageTaken"]),kills=int(r["kills"]),
      fight=r.get("fought")=="1",actor=int(r.get("battleActor")or 0))


def trace(rows,source,goal,alternative,limit,anchor):
    start=rows[anchor]
    require(start["ground"]and start["deck"]==source and start["ready"] and source!=goal and goal>=0,"departure")
    prev=start;last=0;away=None;returned=first=arrived=via=None
    visits=[];changes=[];ceiling=[];swaps=[];impacts=[];active=0;switches=[]
    last_requested=goal
    old_actor=start["actor"]if start["fight"]else None
    status="complete";turns=0;side=0;non_motion=0
    for i in range(1,limit+1):
        now=rows.get(anchor+i)
        if now is None:status="gap";break
        if start["room"]!=now["room"]or start["version"]!=now["version"]:status="geometry";break
        if not now["ready"]:status="blocked";break
        if now["held"]!=prev["issued"]:status="input";break
        if now["ground"] and now["deck"]<0:status="missing_floor";break
        deck=now["deck"]if now["ground"]else -1
        last=i
        if now["form"]!=prev["form"]:swaps.append(i)
        if deck!=source and away is None:away=i
        if away is not None and deck>=0 and (not prev["ground"]or prev["deck"]!=deck):
            visits.append([i,deck])
            if first is None:first=deck
            if deck==source and arrived is None and returned is None:returned=i
            if deck==alternative and via is None:via=i
            if deck==goal and arrived is None:arrived=i
        if now["requested"]:
            if now["goal"]!=last_requested:
                changes.append([i,now["goal"]]);last_requested=now["goal"]
            active+=1
        if now["fight"] and now["actor"]:
            if old_actor is not None and old_actor!=now["actor"]:switches.append(i)
            old_actor=now["actor"]
        if now["top"]and not prev["top"]:ceiling.append(i)
        if now["damage"]>prev["damage"]:impacts.append([i,now["damage"]-prev["damage"]])
        direction=prev["issued"]&3
        if direction in (1,2):
            turns+=int(side and direction!=side);side=direction
        non_motion+=bool(prev["issued"]&~59)
        if arrived is not None:
            status="reached";prev=now;break
        prev=now
    lower=arrived if arrived is not None else min(limit,last+1)
    upper=arrived if arrived is not None else limit
    return dict(status=status,through=last,depart=away,first=first,goal=arrived,alternative=via,return_at=returned,
        interval=[lower,upper],visits=visits,ceilings=ceiling,changes=changes,swaps=swaps,switches=switches,
        injury=impacts,active=active,turns=turns,non_motion=non_motion,kills=prev["kills"]-start["kills"],
        retargeted_before_return=bool(returned is not None and any(c[0]<=returned for c in changes)),
        swap_before_return=bool(returned is not None and any(k<=returned for k in swaps)),
        hit_before_return=bool(returned is not None and any(k<=returned for k in ceiling)))


def measure(folder):
    tape=[x[0]for x in struct.iter_unpack("<I",(folder/"actions.bin").read_bytes())]
    bids=list(read_table(folder/"lift-bids.tsv"))
    counts=Counter()
    keep=[]
    for row in bids:
        counts["queries"]+=1
        visible=row.get("exposed")=="1"
        if visible:counts["exposed"]+=1
        if row.get("compared")=="1":counts["matched"]+=1
        if row.get("changed")=="1":counts["changed"]+=1
        if row.get("applied")=="1":counts["applied"]+=1
        if visible or row.get("changed")=="1"or row.get("compared")=="1":
            keep.append(row)
    wanted={(int(r["room"]),int(r["version"]))for r in keep}
    names=("graph.tsv","geometry.tsv","actions.bin","steering.tsv","lift-bids.tsv")
    files={k:digest(folder/k)for k in names}
    if not keep:return dict(counts=dict(counts),examples=[],missing=[],files=files)
    geometry=shape_at(folder,wanted)
    sample={k for r in keep for k in range(int(r["tick"]),int(r["tick"])+481)}
    rows={}
    for r in read_table(folder/"steering.tsv"):
        t=int(r["tick"])
        if t not in sample:continue
        z=state(r)
        require(0<=t<len(tape)and z["issued"]==tape[t]and t not in rows,"tape")
        rows[t]=z
    examples=[];missing=[]
    for r in keep:
        t=int(r["tick"]);src=int(r["start"]);dest=int(r["goal"]);alt=int(r["proposal"])
        k=int(r["room"]),int(r["version"]);m=rows.get(t)
        if k not in geometry or m is None or k!=(m["room"],m["version"])or not m["ground"]or m["deck"]!=src or not m["ready"]or src==dest or dest<0:
            missing.append(dict(t=t,reason="unbound_start",changed=r.get("changed")=="1"));continue
        q=dict(t=t,geometry=geometry[k],room=k[0],version=k[1],form=m["form"],source=src,goal=dest,
            pad=int(r["pad"]),base=int(r["base"]),alternative=alt,effective=int(r["effective"]),height=m["height"],width=m["width"],
            x=m["x"],y=m["y"],gx=float(r["goalX"]),intent=m["goal"],compared=r.get("compared")=="1",
            exposed=r.get("exposed")=="1",changed=r["changed"]=="1",applied=r["applied"]=="1",key=m["issued"],
            direct=int(r.get("directTicks")or 0),votes=int(r.get("votes")or 0))
        for h in (240,480):q[str(h)]=trace(rows,src,dest,alt,h,t)
        examples.append(q)
    require(len(keep)==len(examples)+len(missing),"coverage")
    return dict(counts=dict(counts),examples=examples,missing=missing,files=files)
