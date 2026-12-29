"""Check current action readiness, waiting and recently consumed inputs separately."""
from __future__ import annotations
from collections import Counter
import struct
import math
from pathlib import Path

from joint_evidence import table,digest
from threat_stream import stream,take,bits,require

LAYOUT=struct.Struct("<4i6f")
LABELS=("t flags before after dash_cd swap_cd phase skill1_cd skill2_cd essence_cd").split()
MARKS=("has_dash ready swap evading invulnerable has_motion skill1 skill2 essence basic repeat").split()


def on(v,k):
    return bool(v["flags"]&(1<<MARKS.index(k)))


def text_field(reader):
    size=0
    for i in range(5):
        value=take(reader,1)[0]
        size|=(value&127)<<(i*7)
        if not value&128:
            require(0<=size<1024,"action length")
            return take(reader,size).decode("utf8")
    raise ValueError("action")


def read_access(file):
    with Path(file).open("rb")as r:
        require(take(r,8)==b"SGREADY1","readiness format")
        n=0
        while True:
            raw=take(r,4)
            if raw==b"\xff"*4:
                require(struct.unpack("<i",take(r,4))[0]==n and not r.read(1),"readiness tail")
                break
            item=dict(zip(LABELS,LAYOUT.unpack(raw+take(r,LAYOUT.size-4)),strict=True))
            require(item["t"]==n and 0<=item["flags"]<1<<len(MARKS),"order")
            require(all(math.isfinite(v)for v in item.values()),"nonfinite")
            require(not on(item,"ready")or on(item,"has_dash"),"unbound dash")
            item["action"]=text_field(r)
            n+=1
            yield item


def reason(v):
    if not on(v,"has_dash"):return "no_action"
    if on(v,"ready"):return "ready"
    return "waiting"if v["dash_cd"]>0 else "unavailable_without_positive_wait"


def crosscheck(q,r):
    require(q["t"]==r["t"]and all(bits(q,k)==on(r,k)for k in ("ready","swap","evading","invulnerable")),"state mismatch")


def audit_access(play):
    end={};seen=Counter();joint=Counter();marked=0;updated=0;stamps=0
    for q,r,stage in zip(stream(play/"threat-inputs.bin",end),read_access(play/"availability.bin"),table(play/"key-stages.tsv"),strict=True):
        crosscheck(q,r)
        require(int(stage["tick"])==q["t"] and int(stage["issued"])==q["key"],"authorization")
        if bits(q,"valid"):
            category=reason(r)
            seen[category]+=1
            if on(r,"swap"):joint[category]+=1
        if q["key"]&32:
            marked+=1
            updated+=int(r["after"]==r["t"])
        stamps+=int(r["after"]==r["t"])
    return dict(file=digest(play/"availability.bin"),n=end["n"],readiness=dict(seen),swap=dict(joint),
        dash_keys=marked,controller_stamps=stamps,simultaneous=updated)


def timing(e,rows,access):
    tick=e["t"]
    same=[j for j in range(max(0,tick-8),tick-2)if rows[j]["room"]==e["room"]and bits(rows[j],"valid")]
    q0=(tick-3)//6*6
    if q0 not in same:anchor="absent"
    elif on(access[q0],"evading"):anchor="in_action"
    elif rows[q0]["held"]&32:anchor="held"
    else:anchor=reason(access[q0])
    possibilities=[reason(access[j])for j in same]
    last=[k for k in range(max(0,tick-48),tick)if rows[k]["room"]==e["room"]and rows[k]["key"]&32 and not rows[k]["held"]&32]
    left=[j for j in same if on(access[j],"ready")and not on(access[j],"evading")and not rows[j]["held"]&32]
    return dict(t=tick,steps=len(same),counts=dict(Counter(possibilities)),anchor=anchor,
        ready=bool(left),swap=any(on(access[j],"swap")for j in same),
        active=any(on(access[j],"evading")for j in same),waiting_all=bool(len(same)==6 and all(k=="waiting"for k in possibilities)),
        last_input=tick-last[-1]if last else None,
        final_wait=access[tick-1]["dash_cd"]if tick and on(access[tick-1],"has_dash")else None,
        action=access[tick-1]["action"]if tick else None)


def around(damage,rows,access):
    result=[timing(r,rows,access)for r in damage]
    return dict(n=len(result),anchor=dict(Counter(r["anchor"]for r in result)),
        seen=sum(r["steps"]==6 for r in result),ready=sum(r["ready"]for r in result),
        waiting=sum(r["waiting_all"]for r in result),swap=sum(r["swap"]for r in result),
        waiting_but_swap=sum(r["waiting_all"]and r["swap"] for r in result),
        active=sum(r["active"]for r in result),blocked_without_input=sum(not r["ready"]and r["last_input"]is None for r in result),
        events=result)
