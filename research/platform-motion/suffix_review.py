"""Observed-prefix verification of remaining commands and relative guidance.

A branch becomes permanently unavailable at its first divergence within an episode.
An independent passive search can still be compared at later timestamps.
"""
from collections import Counter
import io
import math

from flight_projection import consume
from threat_stream import require
from air_course import arm, KEYS
from rolling_recovery import decode as original_decode
from prospective_action import replay

NAMES=("free","protected","tape","feedback","reuse")
REASONS=("readback objective context unknown past_contact missing_jump missing_dash early late support "
         "roof wall ground threat contact ability route limit no_landing").split()
SPEC="age deck key jump dash kind aim score x".split()


def flag(stream):
    x,=consume(stream,"<B")
    require(x in (0,1),"flag")
    return bool(x)


def read_plan(stream):
    if not flag(stream):
        return None
    q=dict(zip(SPEC,consume(stream,"<6i3f"),strict=True))
    n=q["age"]
    require(1<=n<=120 and q["deck"]>=0 and q["score"]>=n and q["kind"] in range(4),"forecast bounds")
    path=q["path"]=[consume(stream,KEYS) for _ in range(n)]
    require(q["key"]==path[0][0] and q["x"]==path[-1][1] and
       all(not u[0]&~51 and u[0]&3!=3 for u in path),"forecast actions")
    for name,bit in (("jump",16),("dash",32)):
        tick=q[name]
        require(-1<=tick<n and [i for i,u in enumerate(path)if u[0]&bit]==([]if tick<0 else [tick]),"forecast ability")
    return q


def option(record):
    plan=record["selected"]
    if not plan:return None
    return {k:plan[k]for k in SPEC}|dict(path=record["trajectory"])


def decode(raw,now):
    r=io.BytesIO(raw)
    require(consume(r,"<i")== (4,),"original arms")
    for _ in range(4):
        hold,=consume(r,"<i")
        require(hold in (0,1,3,6),"preservation")
        arm(r,2,now)
    split=r.tell()
    prior=original_decode(raw[:split],now)
    held,aim,target=consume(r,"<i2f")
    next_in_window=flag(r)
    hz,n=consume(r,"<qi")
    require(hz>0 and n==len(NAMES)and held>=0,"batch")
    outputs={}
    for i,name in enumerate(NAMES):
        require(consume(r,"<i")== (i,),"distinct method")
        if not flag(r):
            outputs[name]=None
            continue
        looked,guarded,kept=flag(r),flag(r),flag(r)
        new,=consume(r,"<i")
        tried=flag(r)
        micros=consume(r,"<q")[0]*1e6/hz
        require(new in (-1,0,1) and micros>=0 and (tried or not micros),"cost")
        reasons=[];air=ground=0;proposed=None;suffix=None
        if tried:
            issues,air,ground,deck,key,age=consume(r,"<6i")
            require(0<=issues<2**len(REASONS) and 0<=air<=120 and 0<=ground<=4500,"extra validation")
            reasons=[k for j,k in enumerate(REASONS)if 1<<j&issues]
            proposed=dict(deck=deck,key=key,age=age)
            suffix=read_plan(r)
            require(bool(suffix)==(issues==0),"authorization")
            if suffix:
                require(all(suffix[k]==v for k,v in proposed.items()) and age==air,"current plan")
        chosen=read_plan(r)
        outputs[name]=dict(lookup=looked,guard=guarded,kept=kept,new=new,tried=tried,us=micros,
            reasons=reasons,air=air,ground=ground,review=proposed,suffix=suffix,chosen=chosen)
    require(not r.read(1),"unclaimed bytes")
    return dict(alternatives=prior,held=held,aim=aim,target=target,following=next_in_window,results=outputs)


def validate_choice(name,history,now,reported):
    """Reconstruct selection without trusting the charge, origin, timing or takeover flags."""
    actual=now["state"]["current"]
    previous=history[-1]if history else None
    old=previous["chosen"]if previous else None
    q=reported;valid=q["suffix"]
    expected=bool(previous and name in NAMES[2:])
    require(q["tried"]==expected,"suffix validation boundary")
    if expected:
        require(previous["actual"]==old["key"],"state after divergence")
        require((now["held"]&63!=old["key"])==("readback"in q["reasons"]),"application")
        changed=now["aim"]!=previous["aim"]or now["target"]!=previous["target"]
        require(changed==("objective"in q["reasons"]),"objective")
        require(("unknown"in q["reasons"])==bool(not now["state"]["known"]),"observed warnings")
        if valid:
            require(not q["reasons"]and valid["deck"]==old["deck"] and
                  all(valid[k]==old[k] for k in ("kind","aim")),"initial guidance")
            for field in ("jump","dash"):
                require(valid[field]==max(-1,old[field]-1),"absolute ability time")
            if name=="tape":
                require([v[0]for v in valid["path"]]==[v[0]for v in old["path"][1:]],"remaining actions")
    else:
        require(not (q["air"]or q["ground"]or q["reasons"]or valid),"unexpected report")
    looked=not (name=="reuse"and valid)
    free=option(now["alternatives"][0])if looked else None
    preserve=bool(name!="free"and free and free["key"]!=actual)
    held=option(now["alternatives"][1])if preserve else None
    proposal=held or free
    source=1 if held else 0 if free else -1
    accepted=bool(valid and (not proposal or valid["score"]<=proposal["score"]))
    require((looked,preserve,source,accepted)==(q["lookup"],q["guard"],q["new"],q["kept"]),"arbitration")
    require(q["chosen"]==(valid if accepted else proposal),"choice")
    cost=q["air"]+q["ground"]
    timing=q["us"]
    for i,used in enumerate((looked,preserve)):
        if used:
            decision=now["alternatives"][i]["summary"]
            cost+=decision["used"];timing+=decision["elapsed"]
    error=None
    if old:
        x,y=old["path"][0][1:]
        error=math.hypot(x-now["state"]["x"],y-now["state"]["y"])
    return dict(**q,actual=actual,when=now["state"]["t"],aim=now["aim"],target=now["target"],
                deviation=error,cost=cost,elapsed=timing,offered=proposal["score"]if proposal else None,
                remaining=old["score"]-1 if old else None)


def timeline(positions,bounds,mode):
    first,span=bounds["begin"],bounds["n"]
    active=True;seen=[];matched=0;ending=bounds["stop"]
    for age in range(span):
        frame=positions[first+age]
        require(frame["following"]==(age>0),"window continuity")
        decision=frame["results"][mode]
        require((decision is not None)==active,"censoring")
        if not active:continue
        row=validate_choice(mode,seen,frame,decision)
        seen.append(row)
        if not row["chosen"]:
            active=False;ending="no_plan"
        elif row["chosen"]["key"]!=row["actual"]:
            active=False;ending="different"
        else:matched+=1
    if mode in NAMES[:2]:
        outcome=replay(positions,first,span,bounds["stop"],"every"if mode=="free"else "every_hold")
        require((outcome["common"],outcome["reason"],len(outcome["decisions"]))==(matched,ending,len(seen)),
                "original cumulative trajectory")
    return dict(common=matched,stop=ending,log=seen)


def summarize(records):
    table={}
    for mode in NAMES:
        totals=Counter();stops=Counter();rejects=Counter();streaks=[]
        for e in records:
            v=e["methods"][mode];log=v["log"]
            stops[v["stop"]]+=1
            totals["common"]+=v["common"]
            totals["initial"]+=int(bool(log[0]["chosen"]))
            longest=run=0
            for j,entry in enumerate(log):
                for k in ("tried","kept","lookup","guard","cost","air","ground","elapsed","us"):
                    totals[k]+=entry[k]
                totals["rows"]+=1
                if entry["tried"]:
                    rejects.update(entry["reasons"])
                    totals["above"]+=entry["deviation"]>.12
                verified=entry["suffix"]
                run=run+1 if verified else 0
                longest=max(longest,run)
                if verified:
                    a=verified["score"]-entry["remaining"]
                    totals["price_change"]+=abs(a)>.0001
                    totals["renewed"]+=1
                    totals["later_contact"]+=verified["age"]>log[j-1]["chosen"]["age"]-1
                    totals["changed_move"]+=verified["key"]!=log[j-1]["chosen"]["path"][1][0]
                    totals["above_renewed"]+=entry["deviation"]>.12
                curr=entry["chosen"]
                if j and curr:
                    previous=log[j-1]["chosen"]
                    for op in ("jump","dash"):
                        if previous[op]>=1 and curr[op]>=0:
                            totals[op+"_later"]+=curr[op]>previous[op]-1
                            totals[op+"_early"]+=curr[op]<previous[op]-1
            streaks.append(longest)
        table[mode]=dict(totals=dict(totals),reasons=dict(rejects),stops=dict(stops),longest=streaks)
    return table
