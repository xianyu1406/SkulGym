"""Strict passive-only telemetry. No absence of a channel is scored as a safe prediction."""
from __future__ import annotations
from collections import Counter
import math,struct
from pathlib import Path

from air_handover import read_table, digest
from joint_binary import read_tape
from joint_evidence import distribution

HEADER=struct.Struct("<8sq")
ROW=struct.Struct("<10i15f11i10f5i")
FOE=struct.Struct("<i17f")
SHOT=struct.Struct("<i8f")
BOX=struct.Struct("<2i7f")
DANGER=struct.Struct("<11f2i")
FOOTER=struct.Struct("<iiiq")
LABELS=("t room unity sampled held key flags facing air player "
        "x y x0 y0 vx vy width height hp maximum shield taken dt unity_dt actor_dt "
        "sequence side base skill trade early_skill early_trade protection request moving since_dash "
        "p3 p9 p21 e9 legacy baseline residual policy cost threshold "
        "foes shots boxes risks source").split()
BITS=("valid ground ready evading invulnerable blocked dialog transformed collider jump "
      "collected swap left right ceiling projectile_channel box_channel invulnerability_channel").split()
RISK_FIELDS="x y vx vy w h amount ux uy rx ry start end".split()


def require(value,reason):
    if not value:raise ValueError(reason)


def take(r,n):
    value=r.read(n)
    require(len(value)==n,"short record")
    return value


def finite(values):
    require(all(math.isfinite(q)for q in values),"nonfinite")


def one(r,layout):
    values=layout.unpack(take(r,layout.size));finite(values)
    return values


def bits(row,label):
    return bool(row["flags"]&(1<<BITS.index(label)))


def stream(file,closing):
    with Path(file).open("rb")as r:
        magic,hz=HEADER.unpack(take(r,HEADER.size))
        require(magic==b"SGTHRT01"and hz>0,"type or frequency")
        count=0;work=0
        while True:
            a=take(r,4)
            if a==b"\xff"*4:
                frames,hits,detached,total=one(r,FOOTER)
                require(count==frames and not r.read(1)and hits>=0 and detached>=0 and total>=work,"footer")
                closing.update(n=count,hits=hits,hz=hz,detached=detached,seconds=total/hz,readout_seconds=work/hz)
                return
            values=ROW.unpack(a+take(r,ROW.size-4));finite(values)
            row=dict(zip(LABELS,values,strict=True))
            require(row["t"]==count and 0<=row["flags"]<1<<len(BITS)and 0<=row["key"]<16384,"clock or mask")
            require(all(0<=row[k]<=65536 for k in ("foes","shots","boxes","risks"))and row["risks"]<=80,"body counts")
            require(bits(row,"collected")or not row["risks"],"absent geometry")
            require(0<=row["early_trade"]<=row["trade"]and 0<=row["early_skill"]<=row["skill"]and
                    0<=row["sequence"]<=row["base"]and row["side"]>=0 and 0<=row["protection"]<=1,"unbound consumer")
            require((row["protection"]==1)==(row["request"]>=0),"protection input")
            if row["sequence"]:
                require(all(-1e-6<=row[k]<=1.00001 for k in ("p3","p9","p21","e9")),"prediction range")
                require(abs(.2*row["legacy"]+.8*row["p9"]-row["policy"])<2e-6,"sequence contribution")
            enemies=[one(r,FOE)for _ in range(row["foes"])]
            shots=[one(r,SHOT)for _ in range(row["shots"])]
            blocks=[one(r,BOX)for _ in range(row["boxes"])]
            hazard=[one(r,DANGER)for _ in range(row["risks"])]
            require(all(len({x[0]for x in group})==len(group)for group in (enemies,shots,blocks)),"ambiguous ids")
            require(all(x[1]in(0,1)and x[-1]in(0,1)and x[2]<=x[4]and x[3]<=x[5]for x in blocks),"box")
            require(not blocks or bits(row,"box_channel")and row["source"]in {x[0]for x in enemies},"owner mismatch")
            require(not shots or bits(row,"projectile_channel"),"missing projectile coverage")
            elapsed,=struct.unpack("<q",take(r,8))
            require(elapsed>=0,"timing")
            row.update(enemy=enemies,shot=shots,box=blocks,risk=hazard,us=1e6*elapsed/hz)
            work+=elapsed;count+=1
            yield row


def receipts(path):
    data=[];clock=-1;last=-1
    for i,q in enumerate(read_table(path)):
        t=int(q["last"]);when=int(q["when"]);result=int(q["result"]);active=int(q["reading"])
        amount=float(q["amount"])
        require(int(q["number"])==i+1 and t>=last and when>=clock and result in (0,1)and active in (0,1)and math.isfinite(amount),"contact receipt")
        data.append(dict(t=t,at=when,interior=bool(active),owner=int(q["owner"]),shot=int(q["projectile"]),amount=amount,result=bool(result)))
        last=t;clock=when
    return data


def match(s,q):
    require(bits(q,"collected")and q["t"]==s["t"]and q["room"]==s["geometry"]["room"],"source identity")
    for k,a in (("x0","x"),("y0","y"),("width","width"),("height","height")):
        require(s["body"][a]==q[k],"body mismatch")
    require(len(q["risk"])==len(s["risks"]),"geometry count")
    for item,raw in zip(s["risks"],q["risk"],strict=True):
        require(tuple(item[k]for k in RISK_FIELDS)==raw,"threat geometry mismatch")


def audit(play):
    final={};items=stream(play/"threat-inputs.bin",final)
    outcomes=read_table(play/"outcomes.tsv");control=read_table(play/"key-stages.tsv")
    key=iter(struct.iter_unpack("<I",(play/"actions.bin").read_bytes()))
    saved=iter(read_tape(play/"joint-inputs.bin"));next_frame=next(saved,None);validated=0
    counts=Counter();time=[]
    for q,a,trace,(raw,)in zip(items,outcomes,control,key,strict=True):
        t=q["t"]
        require(t==int(a["tick"])==int(trace["tick"])and q["room"]==int(a["room"])==int(trace["room"]),"timeline")
        require(q["key"]==raw==int(a["mask"])==int(trace["issued"])and q["held"]==int(a["held"]),"final key")
        require(all(math.isclose(q[k],float(a[k]),abs_tol=1e-5,rel_tol=1e-6)for k in ("hp","shield","taken")),"resources")
        if next_frame and t==next_frame["t"]:
            match(next_frame,q);validated+=1;next_frame=next(saved,None)
        for k in ("base","sequence","side","skill","trade","early_skill","early_trade","protection","shots","boxes","risks"):
            counts[k]+=q[k];counts[k+"_ticks"]+=int(q[k]>0)
        for k in BITS:counts["flag_"+k]+=int(bits(q,k))
        counts["moving_checks"]+=int(bool(q["moving"]))
        if q["protection"]:
            require(int(trace["recovery"])==q["request"],"protection decision")
            counts["passed_threshold"]+=int(q["cost"]>q["threshold"])
            counts["protect_changed"]+=int(int(trace["protect"])!=q["request"])
        time.append(q["us"])
    require(next_frame is None and validated>0 and final["n"]==len(time),"joint completeness")
    contact=receipts(play/"hurt-receipts.tsv")
    require(len(contact)==final["hits"]and all(-1<=r["t"]<final["n"]for r in contact),"contact count")
    return dict(runtime=final,counters=dict(counts),paired=validated,measurement=distribution(time),interior=sum(x["interior"]for x in contact),
      files={k:digest(play/k)for k in ("threat-inputs.bin","hurt-receipts.tsv","key-stages.tsv","actions.bin","outcomes.tsv","joint-inputs.bin")})
