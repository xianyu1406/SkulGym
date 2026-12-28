"""Time-to-contact outcomes on a common horizon, including controller handoffs."""
import math
from shadow_contacts import load
from lift_decisions import flag
from first_exposure import inspect as raw
from player_continuity import analyze

UNKNOWN=-(1<<31)
FIELDS=("left","center","right")


def verify_offer(r):
    """Reconstruct all votes. Never turn an unscored endpoint into support."""
    votes=[int(r[x+"Slack"]) for x in FIELDS]
    compared=flag(r,"compared")
    if not compared:
        if flag(r,"changed") or int(r["votes"])!=0 or int(r["rawTarget"])!=-1:
            raise ValueError("unobserved change")
        return
    if (int(r["directTicks"])<=0 or not flag(r,"exposed") or
            int(r["rawTarget"])<0 or r["rawTarget"]==r["base"]):
        raise ValueError("compared branches")
    for label,value in zip(FIELDS,votes,strict=True):
        where=int(r[label])
        duration=int(r[label+"Ticks"])
        if value==UNKNOWN:
            continue
        if (where not in (int(r["start"]),int(r["rawTarget"])) or duration<=int(r["prefixTicks"])
                or not math.isfinite(float(r[label+"X"]))):
            raise ValueError("uncoupled forecast")
        charged=0 if where==int(r["start"])else int(r["directTicks"])
        if value>duration-charged:
            raise ValueError("negative alignment")
    yes=sum(v>0 for v in votes)
    if (yes!=int(r["votes"]) or flag(r,"changed")!=(yes>=2)
            or yes>=2 and r["proposal"]!=r["rawTarget"]):
        raise ValueError("voting rule")


def arrival(data,src,destination,option,window=240):
    if src in (destination,option) or min(src,destination,option)<0:
        raise ValueError("different targets")
    through=data["window"]["confirmed_until"]
    contacts=data["via"]
    if not 0<=through<=window or any(i<1 or i>through for i,d in contacts):
        raise ValueError("unobservable contact")
    tick=next((i for i,d in contacts if d in (destination,option)),None)
    returned=next((i for i,d in contacts if d==src and (tick is None or i<tick)),None)
    bounds=[tick,tick] if tick is not None else [min(window,through+1),window]
    return dict(at=tick,returned=returned,bounds=bounds,unresolved=tick is None and returned is None and through<window,
                anchor=option,goal=destination,through=through)


def inspect(folder,mode):
    q=raw(folder,mode)
    compared=[]
    for r in load(folder/"lift-bids.tsv"):
        verify_offer(r)
        if flag(r,"compared"):
            compared.append(r)
    q.update(candidate_count=len(compared),candidates=compared)
    if q["first"] is None:
        q["decision_trace"]=None
        return q
    t=q["first"];k=t["tick"]
    events={int(r["tick"]):r for r in load(folder/"steering.tsv") if k<=int(r["tick"])<=k+240}
    results=analyze(events,t)
    primary={}
    for key,data in results.items():
        primary[key]=arrival(data,t["source"],t["goal"],t["proposal"])
    q["decision_trace"]=dict(observed=results,waypoint=primary)
    return q
