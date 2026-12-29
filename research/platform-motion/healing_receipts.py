"""Follow a selected object past changes in goal text. All labels are retrospective."""
from bisect import bisect_left, bisect_right
import gzip
import json
import math
from statistics import median

import numpy as np

from optional_journeys import objects, USE, need

HORIZONS=(1,6,30,120,360)


def first(v):
    return v[0] if v else None


def around(array, start, bound):
    return array[bisect_right(array,start):bisect_right(array,bound)]


def location(state, target):
    ids=state["objectIds"] or []
    matches=[j for j,u in enumerate(ids) if u==target]
    need(len(matches)<=1,"local entity identity")
    if not matches:
        return "absent"
    k=matches[0];a=state["objects"]
    return "usable" if a[k*6+2] and a[k*6+3] else "inactive"


def timing(a, key, previous, hz):
    if previous is None:
        return None
    span=[]
    n=len(a["before"])
    for offset in (-2,-1,0,1,2):
        s=key+offset;t=previous+offset
        if min(s,t)<0 or max(s,t)>=n:
            continue
        span.append(dict(offset=offset,start=float(a["before"][s]-a["before"][t])/hz,
                         finish=float(a["end"][s]-a["end"][t])/hz))
    return dict(previous=previous,prior_focus=int(a["interacting"][previous]),steps=key-previous,
                lower=float(a["before"][key]-a["end"][previous])/hz,
                upper=float(a["end"][key]-a["before"][previous])/hz,shifts=span)


def follow(a, t, uid, index, states, pressed, until, hz, actual):
    # Keep the last control of this room. Observations beyond it are a new exposure.
    n=len(a["room"])
    stop=until-1
    need(0<=t<=stop<n and a["room"][t]==a["room"][stop],"episode interval")
    initial=states.get(t)
    available=location(initial,uid) if initial else "not_sampled"
    targets,doors=objects(initial) if initial is not None else ([],[])
    seen=next((q for q in targets if q["id"]==uid),None)
    prior=bisect_left(pressed,t)-1
    nexts=around(pressed,t,stop)
    same=[x for x in nexts if a["interacting"][x]==uid]
    different=[x for x in nexts if a["interacting"][x]!=uid]
    visible=around(index,t,stop)
    picked=[k for k in visible if location(states[k],uid)=="absent"]
    inactive=[k for k in visible if location(states[k],uid)=="inactive"]
    s=slice(t,stop+1)
    hp=[t+1+int(i) for i in np.flatnonzero(np.diff(a["hp"][s])>0)]
    gain=[t+1+int(i) for i in np.flatnonzero(np.diff(a["shield"][s])>0)]
    hurt=[t+1+int(i) for i in np.flatnonzero(np.diff(a["taken"][s])>0)]
    focusing=[t+int(i)for i in np.flatnonzero(a["interacting"][s]==uid)]
    usable=bool(seen and available=="usable")
    bound=first(nexts) if nexts else stop
    first_pair=usable and bool(actual) and (first(focusing)==t)
    label=bool(first_pair and hp and hp[0]<=bound and picked and picked[0]<=bound)
    horizon={}
    for key in (*HORIZONS,None):
        edge=min(t+key,stop) if key is not None else stop
        flag=lambda v:bool(v and v[0]<=edge)
        after=[j for j in visible if j<=edge]
        horizon["end" if key is None else str(key)]=dict(
            read=edge-t,complete=bool(until<n if key is None else t+key<=stop),
            increase=flag(hp),shield=flag(gain),hurt=flag(hurt),focus=flag(focusing),unavailable=flag(inactive),
            same_again=flag(same),other_again=flag(different),gone=flag(picked),
            later_visible=bool(after),linked=bool(label and flag(hp) and flag(picked)),
            health_net=float(a["hp"][edge]-a["hp"][t]),damage_change=float(a["taken"][edge]-a["taken"][t]))
    delta=lambda v:v[0]-t if v else None
    return dict(t=t,room=int(a["room"][t]),uid=uid,actual=bool(actual),confirmed=first_pair,usable=available,
       room_end=stop,next_room=bool(until<n and a["room"][until]!=a["room"][t]),
       code=seen["health"]if seen else None,focus=delta(focusing),next_press=delta(nexts),
       same_again=delta(same),other_again=delta(different),restore=delta(hp),disappears=delta(picked),
       inactive=delta(inactive),proven_health=first(hp)if label else None,
       start_hp=float(a["hp"][t]),damage=float(a["taken"][stop]-a["taken"][t]),
       minimum=float(a["hp"][s].min()),eligible=bool(usable),
       previous=timing(a,t,pressed[prior]if prior>=0 else None,hz),trace=horizon)


def series(root, a, sparse, decisions, hz):
    n=len(a["tick"])
    pressed=[int(j)for j in np.flatnonzero(a["pressed"].astype(np.int32)&USE)]
    anchors=sorted({r["t"]for r in decisions if r["chosen"]=="act potion"})
    need(len(anchors)==sum(r["chosen"]=="act potion"for r in decisions),"single entry per timestamp")
    refused=[r for r in sparse if "either"in r["rejected"]]
    starts=sorted(set(anchors + [v["rejected"]["either"]["t"] for v in refused]))
    edges=[int(j)+1 for j in np.flatnonzero((a["room"][1:]!=a["room"][:-1])|(a["map"][1:]!=a["map"][:-1]))]+[n]
    stop={t:edges[bisect_right(edges,t)] for t in starts}
    mask=np.zeros(n,dtype=bool)
    for t in starts:mask[t:stop[t]]=True
    states={}
    with gzip.open(root/"states.jsonl.gz","rb")as src:
        for line in src:
            local=json.loads(line)
            t=local["frame"]
            if not 0<=t<n or not mask[t]:
                continue
            need(t not in states and local["room"]==a["room"][t] and local["interacting"]==a["interacting"][t],"raw identity")
            states[t]=local
    index=sorted(states)
    material=[]
    for t in anchors:
        request,=[q for q in decisions if q["t"]==t and q["chosen"]=="act potion"]
        need(t in pressed and int(a["held"][t])&USE and not request["issues"],"unacknowledged use")
        uid=int(a["interacting"][t])
        need(uid and uid in {r["id"] for r in request["options"]},"no paid object")
        r=follow(a,t,uid,index,states,pressed,stop[t],hz,True)
        need(r["confirmed"],"unobserved original offer")
        material.append(r)
    allocated=[v["proven_health"]for v in material if v["proven_health"] is not None]
    need(len(set(allocated))==len(allocated),"same visible restoration credited more than once")
    excluded=[]
    for r in refused:
        uid,=r["ids"]
        t=r["rejected"]["either"]["t"]
        z=follow(a,t,uid,index,states,pressed,stop[t],hz,False)
        z.update(start=r["start"],together="all_three"in r["rejected"],proposal=r["rejected"]["either"],
                 later_act=any(q["t"]>=t and q["t"]<stop[t] and q["uid"]==uid for q in material))
        excluded.append(z)
    return dict(receipts=material,declined=excluded,all_use=len(pressed))


def describe(values):
    if not values:
        return dict(n=0)
    order=sorted(values)
    return dict(n=len(values),lo=min(values),median=median(values),hi=max(values))


def summarize(rows):
    periods={}
    for h in (*map(str,HORIZONS),"end"):
        samples=[q["trace"][h] for q in rows]
        fields=("complete","increase","shield","hurt","focus","unavailable","same_again","other_again","gone","later_visible","linked")
        periods[h]={k:sum(bool(q[k]) for q in samples) for k in fields}
    gaps={}
    for k in ("linked","unconfirmed","all"):
        selected=[r for r in rows if k=="all" or r["trace"]["120"]["linked"]==(k=="linked")]
        current=[r["previous"]for r in selected if r["previous"] is not None]
        gaps[k]=dict(n=len(selected),observed=len(current),steps=describe([v["steps"]for v in current]),
                min_delta=describe([v["lower"]for v in current]),max_delta=describe([v["upper"]for v in current]),
                under=sum(v["upper"]<.209 for v in current),straddling=sum(v["lower"]<=.209<=v["upper"] for v in current),
                near=sum(.19<=v["lower"]<=.23 for v in current),shifts={})
        for j in (-2,-1,0,1,2):
            values=[s["start"]for w in current for s in w["shifts"]if s["offset"]==j]
            gaps[k]["shifts"][str(j)]=dict(describe(values),around=sum(.19<=x<=.23 for x in values))
    return dict(count=len(rows),durations=periods,decision_times=gaps)
