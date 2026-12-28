"""Replay pure, episode-local dash estimates. Outcomes of the current action never enter its forecast."""
from __future__ import annotations
import collections
import statistics
from dash_phase import clean, estimate

STOPS=(4,8,12)


def center(values):
    s=sorted(values)
    if not s:raise ValueError("empty location statistic")
    return s[len(s)//2]


def path(history):
    """Use one measured action duration. Median cumulative positions preserve a real time axis."""
    latest=history[-5:]
    if len(latest)<2:
        return None
    duration=center([z["action"]for z in latest])
    selected=[z for z in latest if z["action"]==duration]
    holds=[z["suspended"]for z in selected if not z["ground"] and z["grounded_at"]is None
                   and 0 < z["suspended"] <= duration]
    if len(selected)<2 or not holds:
        return None
    observed=[center([z["x"][i]for z in selected])for i in range(duration)]
    return dict(duration=duration,hold=center(holds),x=observed,n=len(selected),air=len(holds),
                history=[v["t"]for v in selected])


def admit(e):
    if not clean(e):return False
    length=e["action"]
    if not (5<=length<=60 and 1<e["x"][length-1]<7):return False
    trace=[0.,*e["x"][:length]]
    return all(-.05 <= b-a <= 1.1 for a,b in zip(trace,trace[1:]))


def reference(known):
    # Reconstruct the historic trigger and prior on the same eligible traces.
    # This isolated model comparison is not a byte replay of a live controller.
    old=[z for z in known if 5<=z["evasion"]<=30 and z["evasion"]<len(z["x"]) and 1<z["x"][z["evasion"]]<7][-5:]
    durations=[z["evasion"]for z in old]
    motion=[z["action"]for z in known]
    length=estimate(durations)
    width=center([z["x"][z["evasion"]]for z in old]) if old else 2.75
    if len(old)<3:width=(width*len(old)+2.75*(3-len(old)))/3
    # All predictions end at the last predeclared horizon. No future movement button is read.
    xs=[width*j*(2*length-j+1)/(length*(length+1))if j<=length else width for j in range(1,13)]
    return dict(evasion=length,action=estimate(motion),x=xs,n=len(old))


def score(events):
    seen=collections.defaultdict(list)
    comparisons=[]
    last=-1
    for r in events:
        t=r["t"]
        if t<=last:raise ValueError("events out of order")
        last=t
        if "form"not in r:continue
        recent=[e for e in seen[r["form"]]if e["t"]+e["through"]<t]
        baseline=reference(recent)
        candidate=path([e for e in recent if admit(e)])
        if clean(r,True):
            hold=r["suspended"]
            xy={}
            for h in STOPS:
                if h>r["action"] or h>len(r["x"]):continue
                step=r["x"][h-1]
                changed=candidate is not None and h<=candidate["duration"]
                xy[str(h)]=dict(static=abs(step),evade=abs(step-baseline["x"][h-1]),
                 motion=abs(step-(candidate["x"][h-1] if changed else baseline["x"][h-1])))
            trial=dict(t=t,form=r["form"],actual=hold,action=baseline["action"],evasion=baseline["evasion"],
                  motion=candidate["hold"] if candidate else baseline["evasion"],available=candidate is not None,
                  cases=candidate["history"] if candidate else [],count=len(recent),x=xy)
            comparisons.append(trial)
        if clean(r):seen[r["form"]].append(r)
    return comparisons


def report(rows):
    def aggregate(q):
        def metrics(e):
            return dict(n=len(e),mae=statistics.fmean(e)if e else None,
                       exact=sum(x==0 for x in e),p95=sorted(e)[(len(e)*95-1)//100]if e else None)
        vertical={k:metrics([abs(v["actual"]-v[k])for v in q])for k in ("evasion","action","motion")}
        horizontal={str(h):{c:metrics([r["x"][str(h)][c]for r in q if str(h) in r["x"]])
                   for c in ("static","evade","motion")}for h in STOPS}
        return dict(vertical=vertical,horizontal=horizontal)
    return dict(n=len(rows),used=sum(r["available"]for r in rows),complete=aggregate(rows),
                ready=aggregate([v for v in rows if v["available"]]),actors=len({v["form"]for v in rows}))
