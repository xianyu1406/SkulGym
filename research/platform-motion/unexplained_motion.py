"""Recover missing local durations or a residual world drift from completed movement intervals.

For observation only. The corrected point is not collision resolved and cannot authorize an action.
"""
from collections import Counter,defaultdict
import math
from statistics import fmean

from single_feedback import scale, gap, LIMIT
from jump_witness import flag, COUNTERS
from threat_stream import require

VARIANTS=("original","measured_clock","project","last_residual","linear","waning","no_clock","no_clock_motion")


def consecutive(a,b):
    return gap(a,b)is None and all(not (flag(x,"ground") or x["wall"] or x["roof"]or x["evade"])for x in (a,b))and all(
        a[k]==b[k]for k in COUNTERS)


def projection(a,b):
    denom=b["dx"]**2+b["vy"]**2
    if denom==0:return None
    dx,dy=b["x"]-a["x"],b["y"]-a["y"]
    v=60*(dx*b["dx"]+dy*b["vy"])/denom
    return min(1.,max(0.,v))


def decay(newer,older):
    if older is None or newer*older<=0 or abs(older)<=abs(newer):return newer
    return math.copysign(max(0.,2*abs(newer)-abs(older)),newer)


def unexplained(a,b,old_clock,use_time):
    if not consecutive(a,b):return None
    duration=scale(old_clock)if use_time else None
    if duration is None:duration=projection(a,b)
    return None if duration is None else (b["x"]-a["x"])-b["dx"]*duration/60


def physical(now,standard,d,rate,adjust):
    if not adjust or rate is None or rate==1 or rate>1:return standard
    return (now["x"]+rate*(standard[0]-now["x"]),
            now["y"]+rate*max(-25/60,now["vy"]/60-d["g"]*rate))


def solve(positions,clocks,nominal,motor):
    require(len(positions)==len(clocks)==3 and positions[-1] is not None,"observed inputs")
    c,a,b=positions;cc,ca,cb=clocks
    standard=nominal["x"],nominal["y"]
    aligned=gap(a,b)is None
    can_step=aligned and nominal["floor"]<0 and not nominal["flags"]&3
    clean=can_step and consecutive(a,b)
    measured=scale(cb)
    usable=clean and (measured is None or measured<=1)
    guess=projection(a,b)if clean else None
    rate=guess if measured is None else measured
    base=physical(b,standard,motor,measured,can_step)
    projected=physical(b,standard,motor,rate,can_step)
    hidden=physical(b,standard,motor,guess,clean)
    last=unexplained(a,b,ca,True)if usable else None
    old=unexplained(c,a,cc,True)if last is not None else None
    blind=unexplained(a,b,ca,False)if clean else None
    first=unexplained(c,a,cc,False)if blind is not None else None
    delta=0 if last is None else last
    residual=0 if blind is None else decay(blind,first)
    line=delta if old is None else 2*delta-old
    def add(pt,magnitude):
        return pt[0]+magnitude,pt[1]
    return dict(time=measured,guess=guess,clean=bool(clean),term=last,prior=old,
       slowing=bool(last is not None and old is not None and abs(last)<abs(old) and old*last>0),
       points=dict(original=standard,measured_clock=base,project=projected,
         last_residual=add(projected,delta),linear=add(projected,line),waning=add(projected,decay(delta,old)),
         no_clock=hidden,no_clock_motion=add(hidden,residual)))


def deltas(result,after):
    return {k:math.hypot(x-after["x"],y-after["y"])for k,(x,y)in result["points"].items()}


def extract(tag,frames,clocks,forecasts,episodes):
    require(len(frames)==len(clocks)and all((x["t"],x["room"],x["unity"])==(y["t"],y["room"],y["unity"])
        for x,y in zip(frames,clocks,strict=True)),"aligned clocks")
    base={w["begin"]+age:w["begin"]for w in episodes for age in range(w["n"])}
    rows=[]
    for event in forecasts:
        t=event["t"];prior=event["predictions"]["hold"][0]
        require(prior["key"]==frames[t]["key"] and prior["key"] in (0,1,2),"measured action")
        def latest(data):return [data[v]if v>=0 else None for v in range(t-2,t+1)]
        z=solve(latest(frames),latest(clocks),prior,event["parameters"])
        future=frames[t+1]if t+1<len(frames)else None
        stop=gap(frames[t],future)
        rows.append(dict(tag=tag,t=t,window=base[t],gap=stop,**z,error=None if stop else deltas(z,future)))
    require(len(base)==len(rows)==len({r["t"]for r in rows}),"coverage")
    return rows


def metrics(data):
    if not data:return dict(n=0)
    table={}
    for k in VARIANTS:
        grouped=defaultdict(list);wins=losses=added=removed=0
        for z in data:
            x,b=z["error"][k],z["error"]["original"]
            grouped[z["tag"],z["window"]].append(x)
            wins+=x<b-.0001;losses+=x>b+.0001
            added+=int(b<=LIMIT<x);removed+=int(x<=LIMIT<b)
        dist=sorted(r["error"][k] for r in data)
        table[k]=dict(average=fmean(dist),p95=dist[math.ceil(.95*len(data))-1],peak=max(dist),
            window=fmean(fmean(v)for v in grouped.values()),better=wins,worse=losses,
            above=sum(x>LIMIT for x in dist),extra=added,rescued=removed)
    return dict(n=len(data),episodes=len(grouped),methods=table)


def group(rows):
    usable=[x for x in rows if not x["gap"]]
    pool={"all":usable,"with_clock":[q for q in usable if q["time"] is not None],
          "without":[q for q in usable if q["time"] is None],"slowing":[q for q in usable if q["slowing"]],
          "initial":[q for q in usable if q["t"]==q["window"]],"outside":[q for q in usable if not q["clean"]]}
    return dict(n=len(rows),excluded=dict(Counter(x["gap"]for x in rows if x["gap"])),
       groups={k:metrics(v)for k,v in pool.items()})
