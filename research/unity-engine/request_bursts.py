"""Right-censored resource work, lead times and an optimistic polling bound."""
from __future__ import annotations

import math
import statistics

PERIODS=(1,5,10,25,50,100,250)
LEADS=(0,5,20)
MIB=2**20


def check(value,reason):
    if not value:raise ValueError(reason)


def merge(requests,finish):
    """Start at task return. End at notification, never inferred I/O completion."""
    check(finish>0,"invalid end")
    seen=set();spans=[]
    for r in requests:
        a=r["returned"];b=r["callback"] if r["callback"] is not None else finish
        check(r["id"]not in seen and 0<=r["enter"]<=a<=b<=finish,"request order")
        seen.add(r["id"])
        if b>a:spans.append((a,b,r["id"],r["callback"]is None))
    result=[]
    for a,b,token,cut in sorted(spans):
        if not result or a>result[-1]["end"]:
            result.append(dict(start=a,end=b,ids=[token],censored=cut))
        else:
            item=result[-1]
            item["end"]=max(item["end"],b)
            item["ids"].append(token)
            item["censored"]|=cut
    return result


def phase_fraction(span,period,needed=0):
    if not all(math.isfinite(v)for v in (span,period,needed))or span<0 or period<=0 or needed<0:
        raise ValueError("invalid time")
    return min(1.,max(0.,span-needed)/period)


def calculate(requests,begin,finish,hz,wall,private):
    check(hz>0 and finish>begin and len(wall)>1 and len(private)==len(wall),"timeline")
    check(begin<=wall[0]<=wall[-1]<=finish and all(x<=y for x,y in zip(wall,wall[1:])),"clock order")
    intervals=merge(requests,finish)
    check(all(x["start"]>=begin for x in intervals),"unseen start")
    k=signals=quiet=quiet_active=0;events=[];captured=set();large=set();small=set()
    for j in range(len(wall)-1):
        point=int(wall[j])
        while k<len(intervals)and intervals[k]["end"]<=point:k+=1
        active=k<len(intervals) and intervals[k]["start"]<=point
        signals+=int(active)
        delta=int(private[j+1])-int(private[j])
        if abs(delta)<32*MIB:
            quiet+=1;quiet_active+=int(active);continue
        if active:
            captured.add(k)
            if delta>=64*MIB:large.add(k)
            if delta>=32*MIB:small.add(k)
        lead=(point-intervals[k]["start"])*1000/hz if active else None
        events.append(dict(before=j,after=j+1,delta_mib=delta/MIB,
                           direction="increase"if delta>0 else"release",
                           interval=k if active else None,lead_ms=lead,
                           observation_gap_ms=(int(wall[j+1])-point)*1000/hz))
    primary=[e for e in events if e["delta_mib"]>=64]
    denominator=int(wall[-1])-int(wall[0])
    check(denominator>0,"timeline length")
    active_real=sum(max(0,min(int(wall[-1]),v["end"])-max(int(wall[0]),v["start"]))for v in intervals)
    return dict(n=len(wall)-1,busy=signals,quiet=quiet,quiet_busy=quiet_active,events=events,
        ticks=denominator,busy_ticks=active_real,wall_ms=denominator*1000/hz,
        busy_ms=active_real*1000/hz,wall_fraction=active_real/denominator,sample_fraction=signals/(len(wall)-1),
        intervals=intervals,positive_intervals=sorted(large),positive_32_intervals=sorted(small),
        predicted_clusters=len(intervals),hit_clusters=len(large),empty_clusters=len(intervals)-len(large),
        positive_events=len(primary),covered_events=sum(e["interval"]is not None for e in primary),
        possible=phase_grid(primary))


def phase_grid(events,periods=PERIODS,leads=LEADS):
    # Fractions concern a single event and a uniform polling phase, not
    # independent Bernoulli trials or observed performance.
    return [dict(period=t,needed=b,events=len(events),
            fraction=statistics.fmean(phase_fraction(e["lead_ms"]or 0,t,b)for e in events)if events else None)
            for t in periods for b in leads]
