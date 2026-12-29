"""Align outer control receipts to nearby process CPU samples. No rate extrapolation beyond observed ends."""
from bisect import bisect_left
from statistics import fmean,median
import math

MARKS=(2880,5400,18000,36000,90000,180000,240000)


def require(value, context):
    if not value:
        raise ValueError(context)


def active_at(group, stamp, spans):
    # Stage labels are descriptive and can include chapter, room and tick.
    # Match the known start and elapsed time, independently for every slot.
    active=0
    for key,p in group.items():
        require(key in spans and spans[key][0]==p["pid"], "unrelated member")
        _,start,end=spans[key]
        require(start<end, "positive activity")
        active+=start<=stamp<=end
    return active


def activity(samples, slot, pid, spans):
    rows=[]
    for x in samples:
        group=x["processes"]
        if str(slot) not in group:
            continue
        p=group[str(slot)]
        require(p["pid"]==pid and math.isfinite(x["at"]) and p["cpu"]>=0, "process record")
        require(not rows or (rows[-1]["at"]<x["at"] and rows[-1]["cpu"]<=p["cpu"]), "nonmonotone sample")
        rows.append(dict(at=x["at"],cpu=p["cpu"],system=x["cpu"],
                         active=active_at(group,x["at"],spans),phase=p["phase"]))
    require(len(rows)>3, "activity samples")
    return rows


def sample_interval(series, stamp, baseline, total):
    index=bisect_left([v["at"] for v in series],stamp)
    require(1<=index<len(series), "outside observed range")
    before,after=series[index-1],series[index]
    width=after["at"]-before["at"]
    require(0<width<=2 and before["at"]<=stamp<=after["at"], "uncertain timing")
    part=(stamp-before["at"])/width
    local=before["cpu"]+(after["cpu"]-before["cpu"])*part
    def bounded(position):
        return max(0,min(total,position-baseline))
    return dict(low=bounded(before["cpu"]),high=bounded(after["cpu"]),
                wider_low=bounded(series[max(0,index-2)]["cpu"]),
                wider_high=bounded(series[min(len(series)-1,index+1)]["cpu"]),
                estimate=bounded(local),seconds=width,lower_before=stamp-before["at"],
                next_after=after["at"]-stamp,phases=[before["phase"],after["phase"]])


def report(rows, batches, timing, actor, width):
    begin=timing["begun"]
    cpu=timing["process_cpu"]
    ref=timing["start_memory"]["cpu"]
    require(abs(timing["end_memory"]["cpu"]-ref-cpu)<1.e-5, "accounting")
    require(abs(timing["wall"]-timing["monotone_end"]+timing["monotone_begin"])<1.e-5,"monotonic time")
    n=timing["frames"]
    need=timing["finished"]-begin-timing["wall"]
    require(-.1<=need<=2.0, "unaccounted epoch difference")
    old=0
    control=0.
    payments={}
    for b in batches:
        total,advance,wall,latency=b[:4]
        require(0<advance<=360 and old+advance==total<=n and wall>control and latency>0, "receipt order")
        old,control=total,wall
        if total in MARKS:
            payments[total]=wall
    require(old==n==240000 and set(payments)==set(MARKS), "endpoints")
    phases=[r for r in rows if begin<=r["at"]<=begin+timing["wall"]]
    require(len(phases)>=int(timing["wall"]/2) and all(0<=r["system"]<=100 and 1<=r["active"]<=width for r in phases), "system samples")
    result={}
    for m in MARKS:
        wall=payments[m]
        if m==n:
            budget={k:cpu for k in ("estimate","low","high","wider_low","wider_high")}
            budget.update(seconds=0,lower_before=0,next_after=0,phases=["endpoint","endpoint"])
            wall=timing["wall"]
        else:
            budget=sample_interval(rows,begin+wall,ref,cpu)
        require(budget["wider_low"]<=budget["low"]<=budget["estimate"]<=budget["high"]<=budget["wider_high"],
                "order")
        onset=[t for t in phases if t["at"]<=begin+wall]
        require(onset,"active span")
        result[str(m)]=dict(n=m,elapsed=wall,control=payments[m],player=actor[m],sync=payments[m]-actor[m],
           cpu=budget,samples=len(onset),machine_mean=fmean(r["system"]for r in onset),
           machine_median=median(r["system"]for r in onset),active_mean=fmean(r["active"]for r in onset),
           all_active=sum(r["active"]==width for r in onset),system_peak=max(r["system"]for r in onset))
    return dict(epoch_slack=need,snapshots=len(phases),ends=result)


def aggregate(lanes):
    out={}
    for mark in MARKS:
        name=str(mark)
        cases=[v["ends"][name]for v in lanes]
        n=sum(q["n"]for q in cases)
        seconds=math.fsum(q["elapsed"]for q in cases)
        consumed={k:math.fsum(r["cpu"][k]for r in cases) for k in ("estimate","low","high","wider_low","wider_high")}
        out[name]=dict(controls=n,per_control=1.e6*seconds/n,
          per_controller=1.e6*math.fsum(x["player"]for x in cases)/n,
          latency_mean=fmean(v["sync"]for v in cases),largest_abs=max(abs(v["sync"]) for v in cases),
          costs={k:v/n*10000 for k,v in consumed.items()},cpu_per_second={k:v/seconds for k,v in consumed.items()},
          system_mean=fmean(r["machine_mean"]for r in cases),
          exposed=fmean(r["all_active"]/r["samples"] for r in cases),
          simultaneous=fmean(r["active_mean"]for r in cases),
          longest_interval=max(q["cpu"]["seconds"]for q in cases))
    return out


def contrast(a,b):
    values={}
    for mark in MARKS:
        name=str(mark)
        x,y=a[name],b[name]
        v=x["costs"];w=y["costs"]
        values[name]=dict(wall_ratio=y["per_control"]/x["per_control"],
             budget_ratio=w["estimate"]/v["estimate"],conservative=w["low"]-v["high"],
             wider=w["wider_low"]-v["wider_high"],gap=w["estimate"]-v["estimate"],
             upper=w["high"]-v["low"],cpu_ratio=y["cpu_per_second"]["estimate"]/x["cpu_per_second"]["estimate"])
    return values
