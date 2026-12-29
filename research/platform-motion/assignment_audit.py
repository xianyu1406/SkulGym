"""Reproduce sequential assignment and outcomes without a game, renderer or ML framework."""
from __future__ import annotations

from statistics import fmean,median
import math


def check(test,reason):
    if not test:raise ValueError(reason)


def bits_for(tokens):
    raw=bytes.fromhex(tokens)
    check(bool(raw),"empty assignment")
    return [byte>>position&1 for byte in raw for position in range(8)]


def verify_case(sample):
    """Decode a prior sequence only after the proposal has been scored and frozen."""
    coins=bits_for(sample["allocation"])
    stop=sample["bound"];horizon=sample["separation"];clock=sample["observed"]
    check(0<horizon<stop and 0<clock<=stop and horizon*len(coins)>=stop,"clock budget")
    previous=-1;next_tick=0;decisions=[];usable=0;suggested=0
    for p in sample["positions"]:
        tick=p["t"];key=p["original"];send=p["sent"]
        check(previous<tick<clock,"observed order")
        previous=tick
        check(type(p["offered"])is bool and type(p["available"])is bool,"gate flags")
        if p["offered"]:suggested+=1
        if p["available"]:
            usable+=1
            check(p["offered"]and p["option"]!=key,"no real alternative")
        eligible=p["available"]and tick>=next_tick and tick+horizon<stop
        if not eligible:
            check(p["index"]==-1 and p["arm"]==-1 and p["record"]is None and send==key,
                  "unassigned action or outcome")
            continue
        j=len(decisions)
        check(j==p["index"] and p["arm"]==coins[j],"changed assignment")
        check(send==(p["option"]if p["arm"]else key),"unexpected action")
        y=p["record"]
        check(y is not None,"missing assignment outcome")
        check(y["event"]in (0,1),"unrecognised activation")
        for interval,n in (("early",sample["primary"]),("later",horizon)):
            v=y[interval]
            check(n<=horizon and 0<=v["observed"]<=n,"window extent")
            check(v["complete"]==(v["status"]in ("complete","death","victory")),"censor marker")
            if v["status"]=="complete":check(v["observed"]==n,"abbreviated window")
            check(v["first"]is None or 1<=v["first"]<=v["observed"],"hit opportunity")
            for k in ("target_damage","any_damage","harm"):
                check(math.isfinite(v[k])and v[k]>=0,"projection or signed receipt in place of a cost")
            check(v["target_damage"]<=v["any_damage"]+1.e-6,"credited target exceeds all damage")
            check((v["first"]is None)==(v["target_damage"]==0),"inconsistent hit receipt")
        early=y["early"];long=y["later"]
        if early["first"]is not None:
            check(long["first"]==early["first"],"later view changed first event")
        check(early["observed"]<=long["observed"],"short denominator")
        decisions.append(dict(case=sample["case"],start=sample["start"],arm=p["arm"],event=y["event"],
            cluster=(sample["case"],p["unit"]),early=early,later=long))
        next_tick=tick+horizon
    return dict(observed=clock,candidates=len(sample["positions"]),suggested=suggested,usable=usable,allocations=decisions)


def arm_data(rows,horizon,at):
    data=[r[at]for r in rows if r[at]["complete"]]
    times=[v["first"]if v["first"]is not None else horizon+1 for v in data]
    return dict(n=len(rows),valid=len(data),censored=len(rows)-len(data),events=sum(x["event"]for x in rows),
      targets=len({r["cluster"]for r in rows}),hits=sum(x<=horizon for x in times),times=times,
      average=fmean(times)if times else None,median=median(times)if times else None,
      damage=sum(x["target_damage"]for x in data),incoming=sum(x["harm"]for x in data))


def contrast(rows,reference,primary,separation):
    safe=[r for r in rows if r["early"]["complete"]]
    components=[2*(2*r["arm"]-1)*(int(r["early"]["first"]is not None)-reference)for r in safe]
    groups=[[r for r in rows if r["arm"]==i]for i in (0,1)]
    short=[arm_data(g,primary,"early")for g in groups]
    long=[arm_data(g,separation,"later")for g in groups]
    gap=None
    if all(g["valid"]for g in short):
        gap=short[1]["hits"]/short[1]["valid"]-short[0]["hits"]/short[0]["valid"]
    return dict(n=len(rows),primary=short,extended=long,difference=gap,weighted=fmean(components)if components else None)


def summarize(packet):
    visits=packet["visits"]
    reference=packet["reference"];primary=packet["primary"];separation=packet["separation"]
    check(0<=reference<=1 and 0<primary<=separation and separation>0,"score definition")
    check(len(visits)>0 and len(set(row["case"]for row in visits))==len(visits),"duplicate session")
    data=[]
    for s in visits:
        check(s["primary"]==primary and s["separation"]==separation,"different horizons")
        data.append(verify_case(s))
    visit_ids=sorted({s["start"]for s in visits})
    assignments=[q for s in data for q in s["allocations"]]
    counters={k:sum(s[k] for s in data)for k in ("observed","candidates","suggested","usable")}
    counters["empty"]=sum(not s["allocations"] for s in data)
    counters["units"]=len({x["cluster"]for x in assignments})
    valid_ids={s["case"]for s in visits if not s["warning"]}
    eval_group=lambda rows:contrast(rows,reference,primary,separation)
    return dict(counters=counters,total=eval_group(assignments),
        exclude_warnings=eval_group([r for r in assignments if r["case"]in valid_ids]),
        starts={k:eval_group([r for r in assignments if r["start"]==k])for k in visit_ids},
        remove={k:eval_group([r for r in assignments if r["start"]!=k])for k in visit_ids})
