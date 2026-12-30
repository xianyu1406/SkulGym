"""Group real flight outcomes with the point where each candidate stops sharing controlling actions."""
from collections import Counter

from flight_census import statistics
from observed_flight import MODES
from threat_stream import require


def origin(point,observation):
    if observation["stop"]!="contact":return "unknown"
    v=observation["floor"]
    if v==point["target"]:return "edge"
    if v==point["goal"]:return "goal"
    if v==point["source"]:return "back"
    return "other"


def history(event,points,results):
    tag=event["t"];p=points[tag];actual=results[tag]
    label=origin(p,actual)
    base=dict(start=tag,stage=event["bounds"]["stage"],classification=label,support=actual["floor"],
         observed=actual["age"],damage=actual["damage"],ceiling=actual["ceiling"],reversals=actual["reversals"])
    common=min(len(event["methods"][k]["log"])for k in MODES)
    methods={}
    for k in MODES:
        m=event["methods"][k];steps=m["log"];start=steps[0]
        require((m["common"]+(m["stop"]in ("different","no_plan")))==len(steps),"shared-prefix end")
        for i,u in enumerate(steps):
            require(u["when"]==tag+i and u["actual"]==points[u["when"]]["current"]and
                (i+1==len(steps)or u["chosen"]and u["chosen"]["key"]==u["actual"]),"original command history")
        first=start["chosen"]
        delta=None
        if m["stop"]=="different":
            z=steps[-1]
            require(z["chosen"]and z["chosen"]["key"]!=z["actual"],"different")
            delta=dict(t=z["when"],proposal=z["chosen"]["key"],command=z["actual"],held=points[z["when"]]["held"],
                    retained=z["kept"],was_verified=z["tried"] and bool(z["suffix"]),new_price=z["offered"],
                    suffix_price=z["suffix"]["score"] if z["suffix"] else None)
        later=Counter()
        for a,b in zip(steps,steps[1:]):
            if not (a["chosen"]and b["chosen"]):continue
            for ability in ("jump","dash"):
                if a["chosen"][ability]>=1 and b["chosen"][ability]>a["chosen"][ability]-1:
                    later[ability]+=1
        methods[k]=dict(reason=m["stop"],common=m["common"],change=delta,initial=bool(first),
           initial_support=first["deck"]if first else None,initial_movement=first["key"]if first else None,
           initial_depth=first["age"]if first else None,later=dict(later),
           cost=sum(q["cost"]for q in steps),shared_cost=sum(q["cost"]for q in steps[:common]),
           retained=sum(q["kept"]for q in steps),tried=sum(q["tried"]for q in steps),
           confirmed=sum(bool(q["suffix"])for q in steps))
    return dict(**base,shared=common,methods=methods)


def combine_windows(observations):
    results={}
    for k in MODES:
        s=Counter();ends=Counter();changed=Counter()
        for a in observations:
            v=a["methods"][k]
            ends[v["reason"]]+=1
            for label in ("initial","common","cost","shared_cost","tried","retained","confirmed"):s[label]+=v[label]
            for name,qty in v["later"].items():s["delayed_"+name]+=qty
            if v["change"]:
                u=v["change"];changed[a["classification"]]+=1
                s["switches"]+=1
                s["immediate"]+=u["t"]==a["start"]
                s["retained_switch"]+=u["retained"]
                s["ability"]+=bool(u["proposal"]&48)
                s["horizontal"]+=bool(u["proposal"]&3 and u["command"]&3 and u["proposal"]&3!=u["command"]&3)
        results[k]=dict(reasons=dict(ends),disagree=dict(changed),sums=dict(s))
    return dict(n=len(observations),common=sum(x["shared"]for x in observations),
                initial_stage=dict(Counter(e["stage"]for e in observations)),
                outcomes=dict(Counter(e["classification"]for e in observations)),methods=results)


def review(conditions,replay):
    all_times=conditions["query"]["current"]
    q={v["t"]:v for v in all_times}
    results={int(k):v for k,v in conditions["observations"].items()}
    require(len(q)==len(all_times)==conditions["clocks"]["samples"] and set(results)==set(q),"sample count")
    histories=[history(e,q,results)for e in replay["series"]]
    require(len(histories)==len(conditions["query"]["windows"]),"all windows")
    work=list(replay["compared"].values())
    require(len(q)==len(work),"all recomputations")
    return dict(eligible=len(q),confirmations=sum(sum(w["methods"].values())for w in work),
      simulations=sum(w["work"]for w in work),overhead=conditions["clocks"],
      outer=combine_windows(histories),timing=statistics([w["cost"]for w in work],1000000),
      windows=histories)
