"""Position refreshes may change value without changing the identity of a tracked objective."""
from collections import Counter
import io
import json
import math
import struct

from airborne_snapshot import OBS, DANGER, surface
from flight_projection import INPUT, consume
from air_handover import read_table
from air_course import arm
from suffix_review import decode, flag, timeline, option
from threat_stream import require

CONTEXT="room version head source target to battleActor".split()


def confirmed(a,b):
    """Do not infer an object from a matching location, slot, or platform."""
    return bool(a and int(b["tick"])==int(a["tick"])+1 and b["head"] and
            all(a[k]==b[k] for k in CONTEXT) and int(b["battleActor"])!=0 and
            all(int(x["fought"]) and int(x["requested"]) and int(x["actorReady"]) and
                not int(x["inputLock"]) for x in (a,b)) and
            int(b["sampled"])==262143 and int(a["mask"])==int(b["held"]))


def extend(play,raw,markers):
    terrain,maps=surface(play)
    header=struct.pack("<8sii",b"SGAPRE01",markers["n"],len(maps))+terrain
    require(raw.startswith(header),"terrain")
    current={x["t"]for x in markers["current"]}
    facts={int(row["tick"]):row for row in read_table(play/"steering.tsv")if int(row["tick"])in current}
    require(set(facts)==current,"missing tracking labels")
    packet=io.BytesIO(raw)
    packet.seek(len(header))
    out=io.BytesIO();out.write(b"SGAPRTR1"+header[8:])
    evidence={}
    for i in range(markers["n"]):
        a=packet.tell()
        require(consume(packet,INPUT)[0]==i and flag(packet)==(i in current),"position")
        if i in current:
            row=facts[i]
            source,target,goal,aim,x,version,button,_,_,_,count=consume(packet,OBS)
            require((source,target,goal,version,button)==tuple(int(row[k]) for k in ("source","target","to","version","mask")) and
               struct.pack("<2f",aim,x)==struct.pack("<2f",float(row["land"]),float(row["goalX"])) and
               0<=count<=80,"tracking coordinates")
            packet.seek(count*DANGER.size,1)
        out.write(raw[a:packet.tell()])
        if i in current:
            witness=confirmed(facts.get(i-1),row)
            evidence[i]=dict(tracked=witness,aim=aim,target=x)
            out.write(struct.pack("<B",witness))
    out.write(raw[packet.tell():])
    require(len(out.getvalue())==len(raw)+len(current),"one bit field per observation")
    return out.getvalue(),evidence


def decode_current(raw,now):
    r=io.BytesIO(raw)
    require(consume(r,"<i")== (4,),"anchored snapshots")
    for _ in range(4):
        hold,=consume(r,"<i")
        require(hold in (0,1,3,6),"protected horizon")
        arm(r,2,now)
    start=r.tell()
    tracked=flag(r)
    original=decode(raw[:start]+raw[start+1:],now)
    return dict(**original,tracked=tracked)


def identity_filter(previous,now):
    return previous["aim"]!=now["aim"]or (
        previous["target"]!=now["target"]and not now["tracked"])


def decision(name,previous,now,r):
    old=previous["chosen"]if previous else None
    current=now["state"]["current"]
    x=r["suffix"]
    error=None
    require(bool(previous)==r["tried"],"validation clock")
    if old:
        require(old["key"]==previous["actual"] and old["key"]<=2,"prior key")
        error=math.hypot(old["path"][0][1]-now["state"]["x"],old["path"][0][2]-now["state"]["y"])
        require(identity_filter(previous,now)==("objective"in r["reasons"]),"object test")
        require((now["held"]&63!=old["key"])==("readback"in r["reasons"]),"control test")
        require(bool(not now["state"]["known"])==("unknown"in r["reasons"]),"warning channel")
    if x:
        require(old and not r["reasons"] and x["deck"]==old["deck"] and
           all(x[k]==old[k]for k in ("kind","aim"))and
           all(x[k]==max(-1,old[k]-1)for k in ("jump","dash")),"previous plan alignment")
        if name=="tape":
            require([v[0]for v in x["path"]]==[v[0]for v in old["path"][1:]],"same keys")
    lookup=not(name=="reuse" and x)
    free=option(now["alternatives"][0])if lookup else None
    guard=bool(free and free["key"]!=current)
    held=option(now["alternatives"][1])if guard else None
    offer=held or free
    source=1 if held else 0 if free else -1
    kept=bool(x and (not offer or x["score"]<=offer["score"]))
    require((lookup,guard,kept,source,x if kept else offer)==
        (r["lookup"],r["guard"],r["kept"],r["new"],r["chosen"]),"current price")
    work=r["air"]+r["ground"];elapsed=r["us"]
    for i,enabled in enumerate((lookup,guard)):
        if not enabled:continue
        job=now["alternatives"][i]["summary"]
        work+=job["used"];elapsed+=job["elapsed"]
    return dict(**r,actual=current,when=now["state"]["t"],aim=now["aim"],target=now["target"],tracked=now["tracked"],
        deviation=error,cost=work,elapsed=elapsed,offered=offer["score"]if offer else None,
        remaining=old["score"]-1 if old else None)


def stable(x):
    return json.dumps({k:v for k,v in x.items() if k not in ("us","elapsed","tracked")},sort_keys=True)


def trace(positions,bounds,name):
    t=bounds["begin"];n=bounds["n"]
    if name in ("free","protected"):
        replay=timeline(positions,bounds,name)
    else:
        seen=[];active=True;matched=0;stop=bounds["stop"]
        for age in range(n):
            now=positions[t+age]
            request=now["results"][name]
            require((request is not None)==active and now["following"]==(age>0),"closed prefix")
            if not active:continue
            row=decision(name,seen[-1] if seen else None,now,request)
            seen.append(row)
            chosen=row["chosen"]
            if not chosen or chosen["key"]!=row["actual"]:
                active=False;stop="different"if chosen else "no_plan"
            else:matched+=1
        replay=dict(stop=stop,log=seen,common=matched)
    return replay


def pair(before,after,name):
    prior=before["log"];new=after["log"]
    shifted=False;stats=Counter();affected=[];previous=None
    stats["paired"]=min(len(prior),len(new))
    for old,row in zip(prior,new):
        flag_change="objective"in old["reasons"]
        if flag_change:
            stats["changes"]+=1
            stats["witness"]+=row.get("tracked",False)
            stats["qualified"]+=bool(row["suffix"])
            stats["accepted"]+=row["kept"]
            affected.append(row["when"])
            shifted=True
        if not shifted:
            require(stable(old)==stable(row),"control group identity")
        stats["base"]+=old["cost"];stats["new"]+=row["cost"]
        if previous:
            for op in ("jump","dash"):
                for label,e in (("prev",old),("now",row)):
                    past=previous[label]["chosen"];proposed=e["chosen"]
                    if proposed and past[op]>=1 and proposed[op]>past[op]-1:
                        stats[label+"_"+op]+=1
        previous=dict(prev=old,now=row)
    if not shifted or name in ("free","protected"):
        require((len(prior),before["common"],before["stop"])==(len(new),after["common"],after["stop"]),"unchanged history")
    stats["not_observed"]=sum("objective"in v["reasons"]for v in prior[len(new):])
    stats["control_changes"]=int(before["common"]!=after["common"] or before["stop"]!=after["stop"])
    stats["unmatched_before"]=len(prior)-stats["paired"]
    stats["unmatched_after"]=len(new)-stats["paired"]
    return dict(totals=dict(stats),affected=affected)
