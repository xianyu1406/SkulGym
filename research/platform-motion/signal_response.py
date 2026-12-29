"""Separate new contacts, predicted stopping, target changes and executable key proposals."""
from __future__ import annotations

from collections import Counter
import math
import statistics
import struct

from descent_decisions import branch, OPTIONS
from planner_outcomes import ground as one_plan
from flight_projection import consume
from joint_binary import read_tape
from air_handover import read_table
from jump_witness import require

MODES=("reference","signal","stop","both")
PAIRS={"signal":(0,1),"stop":(0,2),"both":(0,3),"add_stop":(1,3),"add_signal":(2,3)}


def timing(source,mode,hz):
    triggers,cut,cost=consume(source,"<iiq")
    require(0<=cut<=triggers and cost>=0 and hz>0, "work counters")
    require(mode!=0 or triggers==0,"reference does not inject contacts")
    require(mode & 2 or cut==0,"positions can only change in motion arms")
    return dict(touch=triggers,clamped=cut,microseconds=cost*1e6/hz)


def ground_effect(a,b,observed):
    ready=bool(a["valid"] and b["valid"] and a["key"]>=0 and b["key"]>=0)
    available=bool(a["valid"] and b["valid"])
    return dict(any=a!=b,ready=ready,support=available and a["target"]!=b["target"],
                path=available and any(a[k]!=b[k] for k in ("target","action","second","boost","delay","departure","aim")),
                complete=a["complete"]!=b["complete"],valid=a["valid"]!=b["valid"],
                budget=a["limit"]!=b["limit"],length=available and a["duration"]!=b["duration"],
                work=a["work"]!=b["work"],jump=ready and bool((a["key"]^b["key"]) & 16),
                dash=ready and bool((a["key"]^b["key"]) & 32),
                steer=ready and bool((a["key"]^b["key"]) & 3),key=ready and a["key"]!=b["key"],
                actual=ready and a["key"]==observed,alternate=ready and b["key"]==observed)


def joint_effect(a,b,observed):
    first=a["selected"];later=b["selected"]
    return dict(any=a!=b,ready=True,nominal=a["preferred"]!=b["preferred"],
        actor=a["chosen"]!=b["chosen"],path=first["path"]!=later["path"],chosen=first!=later,
        key=first["mask"]!=later["mask"],jump=bool((first["mask"]^later["mask"]) & 16),
        dash=bool((first["mask"]^later["mask"]) & 32),steer=bool((first["mask"]^later["mask"]) & 3),
        earlier=first["first"]>later["first"],later=first["first"]<later["first"],
        risk_down=first["risk"]>later["risk"],risk_up=first["risk"]<later["risk"],
        contact=first["clipped"]!=later["clipped"],loss=first["loss"]!=later["loss"],
        attack=a["attack"]["mask"]!=b["attack"]["mask"],defense=a["safe"]["mask"]!=b["safe"]["mask"],
        actual=first["mask"]==observed,alternate=later["mask"]==observed)


def relate(kind, tick, sequence, values, profile, applied):
    require(len(values)==4 and len(profile)==4 and kind in ("ground","joint"),"arms")
    observed=applied&59
    compare=ground_effect if kind=="ground" else joint_effect
    pairs={k:compare(values[l],values[r],observed)for k,(l,r)in PAIRS.items()}
    for j in range(1,4):
        require(not pairs[MODES[j]]["any"] or profile[j]["touch"]>0,"unchanged physics")
    ready=all(pairs[k]["ready"]for k in ("signal","stop","both"))
    keys=[v["key"] if kind=="ground" else v["selected"]["mask"] for v in values]
    joint_only=bool(ready and keys[0]==keys[1]==keys[2] and keys[0]!=keys[3])
    canceled=bool(ready and keys[0]==keys[3] and (keys[1]!=keys[0] or keys[2]!=keys[0]))
    varied=bool(ready and len(set(keys))>1)
    return dict(kind=kind,t=tick,order=sequence,applied=applied,observed=observed,keys=keys,
                pairs=pairs,profile=profile,equal_key_input=ready,only_both=joint_only,
                canceled=canceled,distinct=varied,acts=values)


def verify_ground(row,visit):
    original=row["acts"][0]
    require(int(visit["tick"])==row["t"] and int(visit["id"])==row["order"] and
            int(visit["valid"])==original["valid"] and int(visit["complete"])==original["complete"] and
            int(visit["depth"])==original["depth"],"native ground visit")
    if original["valid"]:
        require(int(visit["op"])==original["action"] and int(visit["target"])==original["target"],"first edge")


def verify_joint(q,first):
    data=q["result"]
    require(first["chosen"]==q["units"][data["selected"]]["id"] and
            first["preferred"]==q["units"][data["nominal"]]["id"] and
            first["stable"]==data["stable"],"actor binding")
    for role in ("inc","joint","attack","safe"):
        require(all(q["options"][role][k]==first[role][k] for k in OPTIONS),"replayed proposal")


def decode(path,play,gap,mode):
    tape=[r[0] for r in struct.iter_unpack("<i",(play/"actions.bin").read_bytes())]
    states=list(read_table(play/"joint-coverage.tsv"))
    require(len(tape)==len(states) and all(int(v["tick"])==i and int(v["final"])==tape[i]
             for i,v in enumerate(states)),"actual key binding")
    records=[];actions=[];attempts=skipped=0
    with path.open("rb")as src:
        require(src.read(8)==b"SGCAPS01","wire format")
        learned,hz,valid=consume(src,"<fqB")
        require(hz>0 and gap==learned and valid in (0,1),"calibration")
        present=play/("all-ground.bin"if mode else "solve-inputs.bin")
        require(valid==int(present.stat().st_size>0),"ground packet")
        if valid:
            n,attempts,skipped=consume(src,"<3i")
            require(n>=0 and skipped>=0 and n+skipped==attempts,"ground counts")
            if mode:
                visits=list(read_table(play/"solve-visits.tsv"))
                require(len(visits)==attempts and not skipped,"all ground records confirmed")
            for i in range(n):
                t,room,version,source,goal,x,y,gx=consume(src,"<5i3f")
                v=states[t]
                require(t>=0 and int(v["room"])==room and int(v["version"])==version,"ground context")
                values=[];metrics=[]
                for j in range(4):
                    values.append(one_plan(src))
                    metrics.append(timing(src,j,hz))
                row=relate("ground",t,i,values,metrics,tape[t])
                row.update(room=room,version=version,start=source,demand=goal,pose=[x,y,gx])
                if mode:
                    verify_ground(row,visits[i])
                records.append(row)
        for j,q in enumerate(read_tape(play/"joint-inputs.bin")):
            t,room,version,held,winner=consume(src,"<5i")
            require(t==q["t"] and q["prior"]==held and room==q["geometry"]["room"] and
                    version==q["geometry"]["version"] and winner==q["units"][q["base"]]["id"],
                    "combat context")
            values=[];metrics=[]
            for i in range(4):
                values.append(branch(src))
                metrics.append(timing(src,i,hz))
            verify_joint(q,values[0])
            row=relate("joint",t,j,values,metrics,tape[t])
            row.update(room=room,version=version)
            actions.append(row)
        require(consume(src,"<2i")==(-1,len(actions))and not src.read(1),"joint record count")
    return records,actions,dict(attempted=attempts,skipped=skipped,controls=len(tape))


def stats(rows):
    times={}
    for index,mode in enumerate(MODES):
        measures=[v["profile"][index] for v in rows]
        t=sorted(x["microseconds"] for x in measures)
        times[mode]=dict(calls=len(t),observed=sum(x["touch"]>0 for x in measures),
                 blocked=sum(x["clamped"]>0 for x in measures),
                 simulated=sum(x["touch"]for x in measures),
                 microseconds=math.fsum(t),median=statistics.median(t)if t else None,
                 p95=t[math.ceil(.95*len(t))-1]if t else None)
    rates={}
    for name in PAIRS:
        comparisons=[v["pairs"][name]for v in rows]
        rates[name]=dict(Counter(k for pair in comparisons for k,flag in pair.items()if flag))
        for pair in comparisons[:1]:
            for k in pair:
                rates[name].setdefault(k,0)
        rates[name].update(aligned_changes=sum(p["key"] and p["actual"]for p in comparisons),
            alternate_matches=sum(p["key"] and p["alternate"]for p in comparisons))
    return dict(n=len(rows),cost=times,pairs=rates,
          jointly= sum(v["equal_key_input"]for v in rows),any_key=sum(v["distinct"] for v in rows),
          only_both=sum(v["only_both"]for v in rows),cancel=sum(v["canceled"]for v in rows))
