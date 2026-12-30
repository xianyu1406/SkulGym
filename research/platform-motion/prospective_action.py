"""Check if a stored future command is still necessary at its predicted issue time."""
from __future__ import annotations

from collections import Counter
from statistics import median
import math

from rolling_recovery import compare,cost
from threat_stream import require

MODES=("every", "every_hold", "when_needed")


def proposed_edges(plan,t):
    return {key:t+plan[key]if plan[key]>=0 else None for key in ("jump","dash")}


def drift(previous,before,now):
    """Compare deadlines. A different proposed floor is observable, not silently merged."""
    if previous is None or not now["valid"]:
        return None
    require(previous["valid"]and now["t"]>previous["t"],"request times")
    result=dict(same=previous["support"]==now["support"],elapsed=now["t"]-previous["t"],
                landing=now["land"]-previous["land"],state_error=before)
    for k in ("jump","dash"):
        a,b=previous[k],now[k]
        result[k]=("absent"if b is None else "new") if a is None else (
            "removed" if b is None else "later" if b>a else "earlier" if b<a else "same")
        result[k+"_delta"]=b-a if a is not None and b is not None else None
    return result


def monitor(step,t,step_mode):
    q=step["state"]
    proposals=step["alternatives"]
    selected=proposals[0]["selected"]
    raw=selected["key"]if selected else None
    normal=cost(proposals[0])
    hold=(step_mode!="every" and selected is not None and raw!=q["current"])
    extra=cost(proposals[1])if hold else None
    use=1 if hold and proposals[1]["selected"] else 0
    result=proposals[use]
    plan=result["selected"]
    info=dict(t=t,original=q["current"],free=raw,valid=plan is not None,used=use,normal=normal,additional=extra)
    if plan:
        info.update(support=plan["deck"],land=t+plan["age"],key=plan["key"],price=plan["score"],
             initial_choice=selected["deck"],cost_delta=plan["score"]-selected["score"],
             long_proof=compare(q,proposals)["bounds"]["6"]["possible"],**proposed_edges(plan,t))
        require(not use or plan["key"]==q["current"],"preserved first action")
    return result,info


def replay(samples,start,n,stop,mode):
    require(mode in MODES and 1<=n<=24,"requested horizon")
    requests=[];changes=[];previous=None;active=None
    entered=start;common=0;end=stop;conflict=None
    for j in range(n):
        t=j+start
        row=samples[t];live=row["state"]
        lag=t-entered
        distance=None;onset=False;proposed=None
        if active:
            path=active["trajectory"]
            require(lag>=1,"proposal read too soon")
            if lag>=len(path):
                onset=True
            else:
                _,x,y=path[lag-1]
                distance=math.hypot(live["x"]-x,live["y"]-y)
                proposed=path[lag][0]
        why=("initial" if not active else "all" if mode!="when_needed" else
             "landing" if onset else "period" if lag>=6 else "drift" if distance>.12 else
             "imminent" if proposed!=live["current"] else None)
        if why:
            active,event=monitor(row,t,mode)
            event.update(when=why,prior=proposed,delay=j)
            requests.append(event)
            if not event["valid"]:
                end="no_plan"
                break
            delta=drift(previous,distance,event)
            if delta:changes.append(delta)
            previous=event;entered=t
        expected=active["trajectory"][t-entered][0]
        if expected!=live["current"]:
            conflict=dict(t=t,at=j,current=live["current"],suggested=expected,checked_at=entered)
            end="different"
            break
        common+=1
    require(all(v["t"]<=start+common for v in requests),"post-divergence request")
    return dict(started=requests[0]["valid"],n=n,common=common,reason=end,
                conflict=conflict,decisions=requests,temporal=changes)


def subset(rows):
    result={}
    for mode in MODES:
        samples=[e["replay"][mode]for e in rows]
        calls=[c for v in samples for c in v["decisions"]]
        deltas=[d for v in samples for d in v["temporal"]]
        same=[d for d in deltas if d["same"]]
        extra=[v for v in calls if v["additional"]]
        steps=sum(q["normal"]["steps"]for q in calls)+sum(q["additional"]["steps"]for q in extra)
        elapsed=sum(q["normal"]["us"]for q in calls)+sum(q["additional"]["us"]for q in extra)
        require(steps<=36000*(len(calls)+len(extra)),"budget accounting")
        result[mode]=dict(n=len(samples),started=sum(v["started"]for v in samples),
          normal=len(calls),extra=len(extra),repeat=sum(v["used"]for v in calls),work=steps,microseconds=elapsed,
          shared=sum(z["common"]for z in samples),outcomes=dict(Counter(v["reason"]for v in samples)),
          eligible_then_absent=sum(v["started"]and v["reason"]=="no_plan"for v in samples),
          reasons=dict(Counter(q["when"]for q in calls)),changes=sum(not v["same"]for v in deltas),
          conflicts=sum(e["conflict"] is not None for e in samples),
          immediate=sum(bool(e["conflict"] and e["conflict"]["at"]==0)for e in samples),
          same=summarize_times(same),all=summarize_times(deltas),
          delayed_jump=sum(any(x["jump"]=="later"for x in v["temporal"])for v in samples),
          delayed_dash=sum(any(x["dash"]=="later"for x in v["temporal"])for v in samples))
    return result


def summarize_times(changes):
    return dict(n=len(changes),jump=dict(Counter(q["jump"]for q in changes)),
       dash=dict(Counter(q["dash"]for q in changes)),
       landing_later=sum(q["landing"]>0 for q in changes),
       landing_earlier=sum(q["landing"]<0 for q in changes),
       landing_delta=median([q["landing"]for q in changes]) if changes else None)
