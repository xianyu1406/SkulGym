"""Projected displacement and gravity in continuous, input-confirmed actor time."""
from __future__ import annotations
from collections import Counter,defaultdict
from statistics import fmean
from character_clock import pulses,classify,INDICES
from movement_stages import records
from jump_witness import flag,separation
from joint_evidence import distribution
from threat_stream import require


def adjacent(a,b):
    return (not separation(a,b) and b["t"]==a["t"]+1 and b["held"]==a["key"]
        and a["body_live"] and b["body_live"] and not flag(a,"transformed")
        and abs(a["width"]-b["width"])<.03 and abs(a["height"]-b["height"])<.04)


def confirmed(segment):
    return all(adjacent(a,b)for a,b in zip(segment,segment[1:]))


def steady_horizontal(segment):
    pp,p,a,b=segment
    dx=a["key"]
    return (dx in (1,2)and p["key"]==pp["key"]==dx
        and all(not q["evade"] and not q["wall"]for q in segment)
        and (1 if dx==2 else -1)*a["dx"]>=.3
        and abs(a["dx"]-p["dx"])<=.02)


def free_fall(segment):
    pp,p,a,b=segment
    return (all(not flag(j,"ground") and not j["roof"] and not j["wall"]
                and not j["evade"] and not j["stage"] for j in segment)
            and all(j["key"]&~3==0 for j in (pp,p,a))
            and abs(a["vy"])<22.)


def time_scales(v,u):
    readings={"fixed":1/60,"global":v["global_dt"],"unity":v["world_dt"]}
    for name in INDICES:
        if v["has_"+name]:readings[name]=v[name]
    if u["has_master"]:readings["later_master"]=u["master"]
    readings["later_global"]=u["global_dt"]
    return readings


def evaluate(segment,before,after,episode,group):
    pp,p,a,b=segment
    d=b["x"]-a["x"];previous=a["x"]-p["x"];prev2=p["x"]-pp["x"]
    shifts=time_scales(before,after)
    error={k:abs(d-a["dx"]*value)for k,value in shifts.items()}
    error.update(rest=abs(d),repeat=abs(d-previous),history=abs(d-.5*(previous+prev2)))
    fall={k:abs((b["vy"]-a["vy"])+40*value) for k,value in shifts.items()}
    fall.update(rest=abs(b["vy"]-a["vy"]),repeat=abs(b["vy"]-2*a["vy"]+p["vy"]),
                history=abs(b["vy"]-a["vy"]-.5*(a["vy"]-pp["vy"])))
    return dict(t=a["t"],episode=episode,group=group,
        steady=steady_horizontal(segment),fall=free_fall(segment),
        horizontal=error,vertical=fall,shifts=shifts,dx=d,report=a["dx"],change=b["vy"]-a["vy"])


def error_table(rows,field):
    grouped=defaultdict(list);events=defaultdict(lambda:defaultdict(list))
    for row in rows:
        for key,value in row[field].items():
            grouped[key].append(value)
            events[key][row["episode"]].append(value)
    return {k:dict(samples=distribution(v),episodes=distribution([fmean(t)for t in events[k].values()]))
            for k,v in grouped.items()}


def summarize(rows):
    useful=[v for v in rows if v["steady"]]
    falling=[v for v in rows if v["fall"]]
    groups={"continuous":(rows,"horizontal"),"steady":(useful,"horizontal"),"fall":(falling,"vertical")}
    for mode,seq,key in (("horizontal",useful,"horizontal"),("vertical",falling,"vertical")):
        for condition in ("equal","actor_slow","actor_fast","world_scaled","local_pause","absent"):
            groups[mode+"_"+condition]=([x for x in seq if x["group"]==condition],key)
    return {name:dict(n=len(data),groups=len({x["episode"]for x in data}),errors=error_table(data,field))for name,(data,field) in groups.items()}


def compare(play,prefix):
    source=records(play)
    meta={}
    clocks=list(pulses(play/"actor-steps.bin",meta))
    require(len(source)==len(clocks)==meta["n"],"input clock")
    excluded=Counter();classes=Counter();episodes=[]
    last=None
    for i,(a,b) in enumerate(zip(source,clocks,strict=True)):
        require(a["room"]==b["room"]and a["t"]==b["t"]and a["clock"]==b["master"],"unbound actor")
        group=classify(b)
        key=(a["epoch"],a["room"],a["form"],group)
        if last!=key:
            episodes.append(dict(group=group,first=i,last=i,room=a["room"],id=prefix+"-"+str(len(episodes))))
        episodes[-1]["last"]=i;classes[group]+=1
        b["episode"]=episodes[-1]["id"];last=key
    observations=[]
    for i,a in enumerate(source):
        if i<2 or i+1==len(source):
            excluded["edge"]+=1
            continue
        part=source[i-2:i+2]
        if not confirmed(part):
            excluded["change_or_gap"]+=1
            continue
        observations.append(evaluate(part,clocks[i],clocks[i+1],clocks[i]["episode"],classify(clocks[i])))
    require(sum(excluded.values())+len(observations)==len(source),"loss count")
    return dict(coverage=meta,excluded=dict(excluded),conditions=dict(classes),segments=episodes,observations=observations)
