"""Compare causal allocation policies for bounded, overlapping diagnostic opportunities."""
from collections import Counter
from observed_flight import scope
from threat_stream import require

RESERVES={"earliest":0,"one":1,"two":2,"four":4,"only":64}


def allocate(series,reserve):
    """Yield the origin of each invitation. Consumption of reserved capacity is never retroactive."""
    require(0<=reserve<=64,"reserve")
    old=None;age=0;scarce=False;slots=used=regular=points=0
    for t,now in enumerate(series):
        if now is None or not now["eligible"]:
            old=None;age=0;scarce=False
            yield ("absent"if now is None else "not_ready"if now["stage"]in (3,4)else "outside",0,False)
            continue
        require(t==now["t"],"position")
        if old is not None and (age==24 or now["held"]!=old["current"] or
                any(now[k]!=old[k]for k in ("room","version","head","actor","source","target","goal"))):
            old=None;age=0;scarce=False
            yield "gap",0,False
            continue
        if old is None and now["stage"]not in (3,4):
            yield "eligible",0,False
            continue
        scarce=scarce or now["stage"]==4
        quota=not scarce and (points>=max(0,256-24*reserve)or (not age and regular>=64-reserve))
        if used==256 or (not age and slots==64)or quota:
            old=None;age=0;scarce=False
            yield "budget",0,False
            continue
        if not age:
            slots+=1;regular+=int(not scarce)
        points+=int(not scarce)
        used+=1;age+=1
        old=now
        yield ("open"if age==1 else "continue"),age,scarce


def assess(states,first,reference):
    """First is the set of first feasible notifications, regardless of capture budget."""
    denominators=Counter()
    for t,x in enumerate(states):
        if x is not None and x["stage"]in (3,4):
            letter="rare" if x["stage"]==4 else "ordinary"
            denominators[letter+"_seen"]+=1
            if x["eligible"]:denominators[letter+"_eligible"]+=1
    original=list(scope(states))
    methods={}
    rare={t for t,x in enumerate(states)if x and x["eligible"] and x["stage"]==4}
    require(first<=rare,"original rare event")
    for name,k in RESERVES.items():
        stats=Counter();selected=[]
        for t,(code,age,priority)in enumerate(allocate(states,k)):
            if not k:require(original[t][:2]==(code,age),"unaltered baseline")
            require(0<=age<=24,"window length")
            if age:
                stats["points"]+=1
                stats["prioritized"]+=priority
                if age==1:stats["windows"]+=1
            x=states[t]
            if not x or not x["eligible"]or x["stage"]not in (3,4):continue
            if x["stage"]==3:
                stats["ordinary_captured"]+=age>0
                continue
            selected.append(dict(t=t,outcome=code,step=age))
            for label,idx in (("rare",rare),("first",first),("anchor",reference)):
                if t in idx:
                    stats[label+("_captured"if age else "_"+code)]+=1
                    if age and code=="continue":stats[label+"_within"]+=1
        stats["empty"]=256-stats["points"]
        require(stats["windows"]<=64 and stats["empty"]>=0,"total charge")
        require(sum(stats["rare_"+z]for z in ("captured","gap","budget"))==len(rare),"rare accounting")
        require(sum(stats["first_"+z]for z in ("captured","gap","budget"))==len(first),"flight accounting")
        stats["sessions_hit"]=int(stats["first_captured"]>0)
        methods[name]=dict(results=dict(stats),details=selected)
    return dict(denominators=dict(denominators,first=len(first),reference=len(reference),
                anchors_available=len(reference&rare),repeated=len(rare-first),sessions_possible=int(bool(first))),
                methods=methods,first=sorted(first),reference=sorted(reference))


def combine(sessions):
    base=Counter();unknown=Counter();stats={k:Counter()for k in RESERVES}
    measured=0
    for q in sessions:
        if not q["data"]:
            unknown.update(q["visible"])
            continue
        measured+=1
        base.update(q["data"]["denominators"])
        for mode,record in q["data"]["methods"].items():stats[mode].update(record["results"])
    return dict(total=len(sessions),measured=measured,unknown=dict(unknown),eligible=dict(base),
        charges={k:dict(v)for k,v in stats.items()})
