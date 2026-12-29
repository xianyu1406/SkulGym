"""Read and validate the extra gate between the original contact proposal and the final command."""
from __future__ import annotations
from pathlib import Path
from collections import Counter
import struct,math,hashlib

from pursuit_report import GATE, DECISION, BRANCH, MOTION, STATUS, decode_decision, count_bytes, block
from flight_projection import INPUT, geometry, pack_scene, consume, motor_check
from jump_witness import flag, require
from post_input import stage_inputs,PIPE,MISSING
from air_handover import read_table,digest
from threat_stream import stream,take
from character_clock import pulses
from command_receipts import Context,Receiver
from joint_evidence import distribution
from joint_binary import MOTOR

HORIZON=120
CAP=24000


def header(f,prior,allocation):
    require(take(f,8)==b"SGSTUDY1","study marker")
    hz,=consume(f,"<q")
    require(hz>0,"bad timer")
    n,=consume(f,"<i")
    require(n==len(prior) and take(f,n)==prior,"different prior")
    n,=consume(f,"<i")
    require(n==len(allocation) and n in (0,32) and take(f,n)==allocation,"allocation mismatch")
    return hz


def gate_read(f,tick,hz):
    t,code,start,age,kind,edge,p,n,ticks=consume(f,GATE)
    require(t==tick and 0<=code<len(STATUS)and edge in (0,1)and 0<=p<=1 and n>=0 and ticks>=0,"entry stage")
    dynamics=dict(zip(MOTION,consume(f,MOTOR),strict=True))
    return dict(t=t,state=STATUS[code],origin=start,age=age,kind=kind,rising=bool(edge),p=p,count=n,
           us=ticks*1.e6/hz,motion=dynamics)


def decision(f,hz):
    pos=f.tell()
    trial=consume(f,DECISION)
    require(trial[1]in (0,30),"number of paths")
    part=take(f,trial[1]*BRANCH.size)
    return pos,trial,part


def recover(f,entry,clock,score):
    at=f.tell()
    proposal=decode_decision(f,entry["unmodified"],entry["kind"])
    require(f.tell()==score,"window length")
    work=proposal.pop("work")
    entry["proposal"]=proposal
    entry["cost"]=work*1.e6/clock
    return at


def read_actions(path,prior,allocation):
    rows=[]
    proposals=allowed_count=applied=bits=next_at=0
    with Path(path).open("rb")as f:
        hz=header(f,prior,allocation)
        for tick in range(CAP+1):
            first,=consume(f,"<i")
            if first==-1:
                q=consume(f,"<5i")
                require(q==(len(rows),proposals,allowed_count,applied,bits) and not f.read(1),"reconcile totals")
                return rows,dict(n=len(rows),offers=proposals,available=allowed_count,changes=applied,allocations=bits,hz=hz)
            f.seek(-4,1)
            item=gate_read(f,tick,hz)
            considered=item["state"]=="Offer"
            if considered:
                require(2<=item["age"]<=24 and item["origin"]==tick-item["age"],"response age")
                pos,_,_=decision(f,hz)
                proposals+=1
            right=f.tell()
            before,after,state,number,arm,when=consume(f,"<6i")
            end=f.tell()
            require(0<=state<64 and all(0<=k<16384 for k in (before,after)),"gate masks")
            item.update(unmodified=before,issued=after,unchanged=bool(state&1),clear=bool(state&2),normal=bool(state&4),
                   terminal=bool(state&8),allowed=bool(state&16),used=bool(state&32),number=number,arm=arm,next_t=when)
            if considered:
                f.seek(pos)
                recover(f,item,hz,right)
                f.seek(end)
            success=bool(considered and item["proposal"]["suggested"])
            allow=success and state&15==7
            require(item["allowed"]==allow,"clear and unchanged")
            allowed_count+=int(allow)
            should=bool(allocation and allow and tick>=next_at and tick+HORIZON<CAP)
            require(item["used"]==should,"blind interval")
            if should:
                require(number==bits and arm==(allocation[bits//8]>>(bits%8)&1),"preselected assignment bit")
                bits+=1;next_at=tick+HORIZON
            else:require(arm==number==-1,"unassigned intervention")
            require(when==next_at,"next window")
            if should and arm==1:
                require(item["proposal"]["key"]==after and before&~3==0 and before!=after,"single deliberate change")
                applied+=1
            else:
                require(before==after,"uncharged action")
            rows.append(item)
    raise ValueError("missing terminal row")


def compare_live_inputs(records,frames,clocks,prior):
    bank=Receiver(prior)
    stats=Counter();work=[]
    for meta,f,c in zip(records,frames,clocks,strict=True):
        t=meta["t"]
        require(t==f["t"]==c["t"] and meta["issued"]==f["key"],"physical command")
        require(f["choices"].get("contact",f["choices"]["spend"])==f["key"],"last original stage")
        original=meta["unmodified"]
        unchanged=all(f["choices"].get(k,original)==original for k in PIPE[2:-2])
        def ordinary(dt):return abs(60*dt-1)<=.01
        normal=bool(c["has_animation"]and all(ordinary(c[k])for k in ("animation","global_dt","world_dt")))
        require(meta["unchanged"]==unchanged and meta["clear"]==(not f["stage"])and meta["normal"]==normal,"exclusions")
        odds=bank.estimate(Context(flag(f,"block"),f["stage"]))
        require(meta["count"]==odds.observations and abs(meta["p"]-odds.probability)<1e-12,"model")
        if meta["state"]=="Offer":
            r=meta["proposal"]
            work.append(meta["cost"])
            stats[r["reason"]]+=1
        if t+1<len(frames):
            require(frames[t+1]["held"]==f["key"],"acknowledgement")
    return dict(reasons=dict(stats),runtime=distribution(work),routine=distribution([r["us"]for r in records]))


def packet(play,destination,frames,live,rates):
    names={"":0}
    for a in frames:
        if a["form"]not in names:names[a["form"]]=len(names)
    order,layouts=geometry(play)
    encoded=count_bytes(rates)
    with destination.open("xb")as f:
        f.write(struct.pack("<8sii",b"SGWIN002",len(frames),len(order)))
        pack_scene(f,order,layouts)
        f.write(struct.pack("<i",len(encoded)));f.write(encoded)
        for row,decision0,y in zip(frames,live,stream(play/"threat-inputs.bin",{}),strict=True):
            raw=block(row,y,names,layouts.get((row["room"],row["version"])))
            f.write(raw[:INPUT.size]);f.write(struct.pack("<i",decision0["unmodified"]))
            f.write(raw[INPUT.size:])
    return dict(frames=len(frames),maps=len(order),payload=digest(destination))


def replay_check(path,live):
    count=0
    with path.open("rb")as replay:
        require(take(replay,8)==b"SGWO002A","counterfactual format")
        n,hz=consume(replay,"<iq");require(len(live)==n and hz>0,"complete replay")
        for i,item in enumerate(live):
            other=gate_read(replay,i,hz)
            for k,val in other.items():
                if k!="us":require(val==item[k],f"causal state mismatch at {i} {k}")
            if item["state"]=="Offer":
                count+=1
                restored=decode_decision(replay,item["unmodified"],item["kind"])
                restored.pop("work")
                require(restored==item["proposal"],f"motion proposal {i}")
        require(consume(replay,"<ii")==(-1,count)and not replay.read(1),"closure")
    return dict(n=n,offers=count,steps=sum(d["proposal"]["steps"]for d in live if "proposal"in d))


def prepare(play,prior,allocation,destination):
    live,decoder=read_actions(play/"pursuit.bin",count_bytes(prior),allocation)
    frames=stage_inputs(play)
    clock={}
    observations=compare_live_inputs(live,frames,pulses(play/"actor-steps.bin",clock),prior)
    status=motor_check(play,{v["t"]:v["motion"]for v in live})
    require(not status["different"],"motion readback")
    if destination is not None:spec=packet(play,destination,frames,live,prior)
    else:spec=None
    return live,dict(source=digest(play/"pursuit.bin"),entries=decoder,timing=observations,motion=status,packet=spec)
