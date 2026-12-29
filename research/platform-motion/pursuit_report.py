"""Signed inputs, causal opportunity gates and independent checks of a local forecast."""
from __future__ import annotations

from collections import Counter,defaultdict
from pathlib import Path
import math
import struct
from command_receipts import Context,Receiver
from flight_projection import geometry,pack_scene,encode,consume,motor_check
from post_input import stage_inputs
from jump_witness import flag,require,LAUNCH
from threat_stream import bits,stream,DANGER
from joint_binary import MOTOR
from joint_evidence import distribution,digest

STATUS="Idle Tentative Gap NoEcho Changed Superseded Actuated Expired Waiting Resource Confidence Offer".split()
REJECT="Pass Body Target Missing Busy Resources Roof Intent Estimate NoLaunch OpenEnd ChangesSupport HardContact StaticDanger Unpriced NewThreat NoEarlier LostWindow CanWait".split()
GATE=struct.Struct("<5iBd iq")
DECISION=struct.Struct("<11iBq")
BRANCH=struct.Struct("<8i2B2Q")
DETAILS="code tested steps key branch wait advance openings first last support suggested work".split()
VALUES="first contacts landing surface wall roof terrain steps launched unpriced low high".split()
MOTION="walk air launch g drop reach duration observedDash strides leaps".split()


def count_bytes(tables):
    book=Receiver(tables)
    rows=[(key[1],key[2],positive,n) for key,positive,n in book.bank.export()if len(key)==3]
    blocks=[struct.pack("<8si",b"SGRATES1",len(rows))]
    for state,kind,hits,count in rows:
        name=kind.encode("utf8")
        blocks.append(struct.pack("<Bi",int(state),len(name))+name+struct.pack("<ii",hits,count))
    hit,n=book.bank.sums[()]
    return b"".join(blocks)+struct.pack("<ii",hit,n)


def block(f,y,form,layout):
    target=next((k for k in y["enemy"]if k[0]==f["actor"]),None) if f["actor"] else None
    fields=list(target[-4:])+[target[3],target[4]]if target else [0.]*6
    hidden=target is not None and bool(target[13] or target[5]<=0)
    flags=[bool(f["deck"]&1),flag(f,"seen")and f["sampled"]==262143,flag(f,"transformed"),f["active"]>0,
           flag(f,"block"),bits(y,"collected"),target is not None,hidden]
    options=sum(int(z)<<j for j,z in enumerate(flags))
    name=f["stage"].encode("utf8")
    n=sum(f[k]for k in LAUNCH)
    require(len(name)<=1024 and f["t"]==y["t"],"frame input")
    common=encode(f,layout,form)
    head=struct.pack("<7i",f["version"],f["epoch"],f["actor"],n,options,len(y["risk"]),len(name))
    risks=b"".join(DANGER.pack(*x)for x in y["risk"])
    return common+head+name+struct.pack("<6f",*fields)+risks


def encode_packet(play,destination,frames,tables):
    names={"":0}
    for a in frames:
        if a["form"]not in names:names[a["form"]]=len(names)
    order,layouts=geometry(play)
    prior=count_bytes(tables)
    with destination.open("xb")as f:
        f.write(struct.pack("<8sii",b"SGWIN001",len(frames),len(order)))
        pack_scene(f,order,layouts)
        f.write(struct.pack("<i",len(prior)));f.write(prior)
        for row,y in zip(frames,stream(play/"threat-inputs.bin",{}),strict=True):
            f.write(block(row,y,names,layouts.get((row["room"],row["version"]))))
    return dict(inputs=len(frames),signatures=digest(destination),scenes=len(order),forms=len(names)-1)


def safety(walk,trial,support):
    if not trial["launched"]:return "NoLaunch"
    if trial["landing"]<0 or trial["surface"]<0:return "OpenEnd"
    if trial["surface"]!=support:return "ChangesSupport"
    if trial["roof"]or trial["wall"]:return "HardContact"
    if trial["terrain"]:return "StaticDanger"
    if trial["unpriced"]or walk["unpriced"]:return "Unpriced"
    if trial["low"]&~walk["low"] or trial["high"]&~walk["high"]:return "NewThreat"
    return None


def rank(rows):
    require(len(rows)==30 and all(0<=r["contacts"]<=22 and 1<=r["first"]<=23 and
           ((r["contacts"]==0)==(r["first"]==23))and 0<=r["steps"]<=88 for r in rows),"branch accounting")
    base,now=rows[:6],rows[6:12]
    for j,(a,b)in enumerate(zip(base,now,strict=True)):
        failure=safety(a,b,now[0]["surface"])
        if failure:return failure,j,-1
        if b["first"]>=a["first"]:return "NoEarlier",j,-1
        if b["contacts"]<a["contacts"]:return "LostWindow",j,-1
    for i,delay in enumerate((2,4,8)):
        arm=rows[(i+2)*6:(i+3)*6]
        if all(not safety(a,w,arm[0]["surface"])and w["first"]<=n["first"]and w["contacts"]>=n["contacts"]
              for a,w,n in zip(base,arm,now,strict=True)):
            return "CanWait",-1,delay
    return "Pass",-1,-1


def decode_decision(file,key,kind):
    r=dict(zip(DETAILS,consume(file,DECISION),strict=True))
    require(0<=r["code"]<len(REJECT) and r["tested"] in (0,30) and r["suggested"]in (0,1) and r["work"]>=0,"decision")
    r["reason"]=REJECT[r["code"]]
    require((r["reason"]=="Pass")==bool(r["suggested"]),"rejection identity")
    expected=key|(24 if kind==3 else 16) if r["suggested"]else key
    require(r["key"]==expected,"preserve lateral command")
    options=[dict(zip(VALUES,consume(file,BRANCH),strict=True))for _ in range(r["tested"])]
    require(sum(u["steps"]for u in options)==r["steps"],"footstep counts")
    if options:
        decision,branch,delay=rank(options)
        require((decision,branch,delay)==(r["reason"],r["branch"],r["wait"]),"independent rank")
        base,now=options[:6],options[6:12]
        require(r["advance"]==min(a["first"]-b["first"]for a,b in zip(base,now))and
                r["openings"]==min(b["contacts"]-a["contacts"]for a,b in zip(base,now)),"opportunity counts")
        require([r["first"],r["last"]]==[fn(t["landing"]for t in now)for fn in (min,max)]and
                r["support"]==now[0]["surface"],"support and time")
    else:
        require(0<r["code"]<=REJECT.index("Unpriced") and not r["suggested"],"missing forecast")
    return dict(r,options=options)


def check_replay(play,out,frames,expect,table):
    model=Receiver(table)
    found=[];counts=Counter();runtime=[];dyn={};gate=[]
    expected={r["t"]+r["after"]["held_goal"]:r["t"]for r in expect["cases"] if r.get("after",{}).get("held_goal")}
    with out.open("rb")as f:
        marker,n,hz=struct.unpack("<8siq",f.read(20))
        require(marker==b"SGWO001A"and len(frames)==n and hz>0,"window report")
        for j,r in enumerate(frames):
            tick,code,origin,age,kind,started,prob,size,cost=consume(f,GATE)
            x=model.estimate(Context(flag(r,"block"),r["stage"]))
            require(j==tick==r["t"] and 0<=code<len(STATUS)and size==x.observations and abs(prob-x.probability)<1.e-13,"availability estimate")
            dyn[j]=dict(zip(MOTION,consume(f,MOTOR),strict=True))
            counts[STATUS[code]]+=1
            gate.append(cost*1.e6/hz)
            if STATUS[code]!="Offer":continue
            require(0<=origin<tick and 2<=age<=24 and age==tick-origin and prob>=.8 and size>=3,"mature candidate")
            result=decode_decision(f,r["key"],kind)
            delay=result.pop("work")*1.e6/hz
            runtime.append(delay)
            found.append(dict(t=tick,origin=origin,age=age,kind=kind,prob=prob,observation_count=size,original=r["key"],before=r["stage"],
                  command_time=delay,expected=expected.get(tick)==origin,**result))
        require(consume(f,"<ii")==(-1,len(found))and not f.read(1),"trailing input")
    verification=motor_check(play,dyn)
    require(not verification["different"],"different internal dynamics")
    offered={r["t"]:r["origin"]for r in found}
    return dict(measure=verification,n=n,gates=dict(counts),initial=len(expected),matched=sum(r["expected"]for r in found),
          earlier_only=sorted([list(q)for q in expected.items()-offered.items()]),
          current_only=sorted([list(q)for q in offered.items()-expected.items()]),
          gate_stats=distribution(gate),decision_stats=distribution(runtime),data=found)


def totals(data):
    wanted=[r for r in data if r["suggested"]]
    return dict(n=len(data),offered=len(wanted),reasons=dict(Counter(r["reason"]for r in data)),
        actions=dict(Counter(str(r["kind"]) for r in wanted)),by_use=dict(Counter(r["before"]for r in wanted)),
        earlier=distribution([r["advance"]for r in wanted]),duration=distribution([r["last"]for r in wanted]),
        gains=distribution([r["openings"]for r in wanted]),cost=distribution([r["command_time"]for r in data]),
        steps=distribution([r["steps"]for r in data]),horizon_miss=sum(r["last"]>22 for r in wanted))
