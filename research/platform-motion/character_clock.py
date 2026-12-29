"""Independent observation of per-actor clocks and environmental time steps."""
from __future__ import annotations
from pathlib import Path
import math
import struct
from collections import Counter

from threat_stream import stream, take, require, bits
from joint_evidence import distribution, digest

HEADER=struct.Struct("<8sq")
PULSE=struct.Struct("<4i14fq")
TRAILER=struct.Struct("<iq")
FIELDS=("t room unity channels global_dt world_dt master scale local effect effect_scale effect_local "
        "animation animation_scale animation_local projectile projectile_scale projectile_local elapsed").split()
INDICES=("master","effect","animation","projectile")


def pulses(path,summary):
    with Path(path).open("rb")as f:
        magic,rate=HEADER.unpack(take(f,HEADER.size))
        require(magic==b"SGTIME01"and rate>0,"clock source")
        n=cost=0
        while True:
            first=take(f,4)
            if first==b"\xff"*4:
                count,ticks=TRAILER.unpack(take(f,TRAILER.size))
                require(count==n and cost==ticks and not f.read(1),"clock totals")
                summary.update(n=n,ticks=ticks,seconds=cost/rate,hz=rate)
                return
            values=PULSE.unpack(first+take(f,PULSE.size-4))
            require(all(math.isfinite(v)for v in values),"nonfinite time")
            q=dict(zip(FIELDS,values,strict=True))
            require(q["t"]==n and q["elapsed"]>=0 and 0<=q["channels"]<16,"chronology")
            for i,name in enumerate(INDICES):
                observed=bool(q["channels"]&(1<<i))
                q["has_"+name]=observed
                if not observed:
                    require(all(v==0 for v in values[6+3*i:9+3*i]),"unstamped rate")
                else:
                    require(q[name]>=0,"negative tick")
            q["us"]=q["elapsed"]*1.e6/rate
            n+=1;cost+=q["elapsed"]
            yield q


def classify(q):
    if not q["has_master"]:return "absent"
    if q["global_dt"]==0:return "world_pause" if q["master"]==0 else "local_during_pause"
    if q["master"]==0:return "local_pause"
    if abs(q["global_dt"]*60-1)<=.01:
        ratio=q["master"]/q["global_dt"]
        return "actor_slow" if ratio<.9 else "actor_fast" if ratio>1.1 else "equal"
    return "world_scaled"


def scan(play):
    meta={};second={};times=[];bins=Counter();runs=Counter();scales=Counter()
    last_room=None;before=None;longest=Counter();age=0
    for clock,body in zip(pulses(play/"actor-steps.bin",meta),stream(play/"threat-inputs.bin",second),strict=True):
        require(all(clock[k]==body[k]for k in ("t","room","unity")),"clock alignment")
        require(clock["global_dt"]==body["dt"]and clock["world_dt"]==body["unity_dt"]and clock["master"]==body["actor_dt"],"previous monitor")
        times.append(clock["us"])
        key=classify(clock)
        if clock["room"]!=last_room or before!=key:
            runs[key]+=1;age=0
        age+=1;bins[key]+=1
        longest[key]=max(longest[key],age)
        last_room=clock["room"];before=key
        if bits(body,"valid"):bins["usable_"+key]+=1
        if clock["has_master"]:
            scales["%.5g"%clock["scale"]]+=1
        for name in INDICES:
            bins["observed_"+name]+=int(clock["has_"+name])
    require(meta["n"]==second["n"],"boundaries")
    return dict(meta=meta,groups=dict(bins),episodes=dict(runs),longest=dict(longest),scales=dict(scales),cost=distribution(times),
                hash=digest(play/"actor-steps.bin"))
