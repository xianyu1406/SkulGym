"""Compare post-selection penalties and pre-selection ranking on real feasible first edges.

The selector deliberately receives only the nominal cost and the two original perturbation
outcomes. Other movement scales are for evaluation only.
"""
from __future__ import annotations

from collections import Counter
import math
from pathlib import Path
import struct

from jump_witness import require

HEADER=struct.Struct("<8si7f3i")
MOVE=struct.Struct("<B8i5f")
BODY=struct.Struct("<6i3f")
SUMMARY=struct.Struct("<2BifiiB")
CHOICE=struct.Struct("<iBiiBBii")
RESULT=struct.Struct("<Biif")
PARAMS=("valid","source","target","action","branch","second","boost","delay","duration",
        "departure","aim","x","cost","lane")
OPTIONS=(.965,1.035,.98,1.02,.94,1.06,1.)
CHECK=(2,3,4,5)


def f32(v):
    return struct.unpack("<f",struct.pack("<f",v))[0]


def take(src,layout):
    raw=src.read(layout.size)
    require(len(raw)==layout.size,"truncated candidate data")
    return layout.unpack(raw)


def motion(src):
    q=dict(zip(PARAMS,take(src,MOVE),strict=True))
    require(q["valid"] in (0,1) and all(math.isfinite(v)for v in q.values()),"movement")
    require(q["duration"]>=0 and (bool(q["valid"]) or all(not x for x in q.values())),"nominal state")
    return q


def plan(src):
    q=motion(src)
    complete,boundary,depth,score,key,work,limit=take(src,SUMMARY)
    require(complete in (0,1) and boundary in (0,1) and limit in (0,1) and depth>=0 and work>=0,
            "decision domains")
    if not math.isfinite(score):
        require(score==math.inf and not q["valid"] and key==-1 and not complete and not boundary and not depth,
                "invalid no-solution record")
        q.update(score_status="no_route")
        score=None
    return dict(q,complete=complete,boundary=boundary,depth=depth,score=score,key=key,work=work,limit=limit)


def probes(src):
    out=[]
    for _ in OPTIONS:
        success,work,frames,x=take(src,RESULT)
        require(success in (0,1) and 1<=work<=136 and math.isfinite(x),"movement trial")
        require(frames==work if success else frames==0 and x==0,"trial termination")
        out.append(dict(passed=bool(success),work=work,frame=frames,x=x))
    return out


def parse(file,original):
    with Path(file).open("rb") as src:
        header=take(src,HEADER)
        require(header[:2]==(b"SGRANK01",7) and tuple(header[2:9])==tuple(map(f32,OPTIONS)),"trace version")
        n,attempts,skip=header[-3:]
        require(len(original)==n==attempts and skip==0,"all ground requests")
        for observed in original:
            i,t,room,version,start,demand,x,y,gx=take(src,BODY)
            require((i,t,room,version,start,demand)==tuple(observed[k]for k in
                 ("order","t","room","version","start","demand")) and observed["pose"]==[x,y,gx],"snapshot identity")
            base=plan(src);free=plan(src)
            require(base==observed["acts"][0],"original decisions and work")
            trials,scheduled,limit,cost,a,b,index,num=take(src,CHOICE)
            require(0<=num<500 and scheduled in (0,1) and a in (0,1) and b in (0,1) and
                    0<=cost<=limit and 0<=trials<=12,"capture bounds")
            require((num>0 and 0<=index<num) if base["valid"] else (num==0 and index==-1),"first action")
            pool=[]
            for j in range(num):
                key,rank,reset=take(src,struct.Struct("<ifB"))
                action=motion(src)
                require(math.isfinite(rank) and rank>=action["cost"] and key>=-2 and reset in (0,1),"proposal data")
                require(action["valid"] and all(action[k]==base[k]for k in ("source","target","branch","action")),
                        "unrelated edge")
                stress=probes(src);nominal=probes(src)
                require(nominal[6]["passed"] and nominal[6]["frame"]==action["duration"] and nominal[6]["x"]==action["x"],
                     "first contact reproduction")
                pool.append(dict(key=key,rank=rank,adjusted=bool(reset),move=action,stress=stress,nominal=nominal))
            if num:
                require(index==min(range(num),key=lambda j:pool[j]["rank"]),"ranking must reproduce the solver")
                top=pool[index];actual=top["move"].copy()
                if scheduled:
                    for good in (a,b):
                        if not good:
                            actual["cost"]=f32(actual["cost"]+21.)
                require(actual=={k:base[k]for k in PARAMS} and top["key"]==base["key"],"post penalty")
                if scheduled and cost<limit:
                    require([v["passed"]for v in top["stress"][:2]]==[bool(a),bool(b)] and
                            sum(v["work"]for v in top["stress"][:2])==cost,"exact charge")
            yield dict(order=i,t=t,room=room,version=version,source=start,demand=demand,x=x,y=y,gx=gx,
                 attempts=trials,extra_work=cost,checked=bool(num and scheduled and cost<limit),
                 exhaustion=bool(num and scheduled and limit==cost),base=base,free=free,
                 winner=index,candidates=pool,observed=observed["observed"])
        hz,elapsed=take(src,struct.Struct("<qq"))
        require(hz>0 and elapsed>=0 and not src.read(1),"clock closure")


def select(choices):
    """Exhaustive selection and an independent early-stop check.

    Only rank and the two training outcomes exist at this interface. Iterate by lower bound
    in the secondary pass and break ties by original sweep index.
    """
    require(bool(choices),"no candidates")
    for score,small,large in choices:
        require(math.isfinite(score) and type(small) is bool and type(large) is bool,"choice")
    def score(k):
        base,a,b=choices[k]
        return f32(base+21*((not a)+(not b))),k
    all_rows=min(range(len(choices)),key=score)
    best=None
    used=[]
    for k in sorted(range(len(choices)),key=lambda m:(choices[m][0],m)):
        if best is not None and (choices[k][0],k)>=score(best):
            break
        used.append(k)
        if best is None or score(k)<score(best):
            best=k
    require(best==all_rows,"simple lower bound")
    return all_rows,used


def tally_keys(item,kind):
    return tuple(int(x["passed"])for x in item[kind])


def candidate_comparison(data,kind="stress"):
    candidates=data["candidates"]
    selected=data["winner"]
    before=candidates[selected]
    offers=[(v["rank"],v[kind][0]["passed"],v[kind][1]["passed"])for v in candidates]
    best,used=select(offers)
    after=candidates[best]
    original=tally_keys(before,kind)
    corrected=tally_keys(after,kind)
    delta=[corrected[j]-original[j] for j in CHECK]
    def work(indexes):
        return sum(candidates[j][kind][s]["work"]for j in indexes for s in (0,1))
    unique={tuple(v["move"][k]for k in ("departure","aim","second","boost","delay","lane"))
            for v in candidates}
    eligible=min(before["key"],after["key"])>=0
    return dict(size=len(candidates),unique=len(unique),index=best,used=used,change=best!=selected,
            action=eligible and before["key"]!=after["key"],valid=eligible,
            second=before["move"]["second"]!=after["move"]["second"],
            boost=before["move"]["boost"]!=after["move"]["boost"],
            delay=before["move"]["delay"]!=after["move"]["delay"],
            origin=before["move"]["departure"]!=after["move"]["departure"],
            original=original,proposed=corrected,pair=sum(delta),wins=sum(v>0 for v in delta),loss=sum(v<0 for v in delta),
            rank_cost=after["rank"]-before["rank"],
            expected_frames=after["move"]["duration"]-before["move"]["duration"],
            motion_shift=after["move"]["x"]-before["move"]["x"],
            position=abs(after["move"]["departure"]-data["x"])-abs(before["move"]["departure"]-data["x"]),
            old_key=before["key"],new_key=after["key"],before_starts=before["adjusted"],after_starts=after["adjusted"],
            aligned=eligible and before["key"]==data["observed"],planned=eligible and after["key"]==data["observed"],
            effort_before=work([selected]),effort_full=work(range(len(candidates))),effort_bound=work(used))


def assess(record):
    x,y=record["base"],record["free"]
    neutral=dict(y)
    neutral["cost"]=x["cost"]
    neutral["score"]=x["score"]
    exists=bool(record["candidates"])
    out=dict(t=record["t"],index=record["order"],room=record["room"],valid=exists,
              price_move=x["cost"]!=y["cost"],price_total=x["score"]!=y["score"],
              substantive=x!=neutral,changed=x["key"]!=y["key"],work=x["work"]!=y["work"],
              current=x["work"],original_extra=record["extra_work"],
              entered=record["checked"],depleted=record["exhaustion"],size=len(record["candidates"]),
              original=record["winner"],edge=x["action"] if exists else None)
    if exists:
        stress=candidate_comparison(record)
        nominal=candidate_comparison(record,"nominal")
        out.update(stress=stress,nominal=nominal,origin_dependence=stress["index"]!=nominal["index"],
           motion_trial={k:record["candidates"][j]["move"] for k,j in (
              ("reference",record["winner"]),("reranked",stress["index"]),("sensitivity",nominal["index"]))})
    return out


def rates(cases,which):
    records=[q[which] for q in cases]
    prior=[sum(q["original"][j]for q in records)for j in range(7)]
    new=[sum(q["proposed"][j]for q in records)for j in range(7)]
    fields=("size","unique","change","action","valid","second","boost","delay","origin","pair","wins","loss",
            "effort_before","effort_full","effort_bound","before_starts","after_starts","expected_frames")
    stats={k:sum(v[k]for v in records) for k in fields}
    require(stats["pair"]==stats["wins"]-stats["loss"]==sum(new[2:6])-sum(prior[2:6]),"paired effect")
    return dict(n=len(cases),before=prior,after=new,stats=stats,
        affected=sum(1 for q in records if q["action"] and q["aligned"]),
        by_action=dict(Counter(v["edge"] for v in cases if v[which]["change"])),
        touched=sum(len(v["used"])for v in records),
        worse=sum(v["pair"]<0 for v in records),better=sum(v["pair"]>0 for v in records),
        selected_fails=sum(sum(q["original"][:2])<2 for q in records),
        reranked_fails=sum(sum(q["proposed"][:2])<2 for q in records),
        extra_rank=math.fsum(v["rank_cost"]for v in records),
        total_departure=math.fsum(v["position"]for v in records),
        absolute_landing=math.fsum(abs(v["motion_shift"])for v in records),
        maximum_work=max((v["effort_bound"]for v in records),default=0))


def summarize(rows):
    stable=[v for v in rows if v["entered"]]
    charges=("valid","price_move","price_total","substantive","changed","work","current",
             "original_extra","depleted","size")
    return dict(n=len(rows),counts={k:sum(v[k]for v in rows)for k in charges},
            comparable=len(stable),alternative_start=sum(v["origin_dependence"] for v in stable),
            primary=rates(stable,"stress"),sensitivity=rates(stable,"nominal"))
