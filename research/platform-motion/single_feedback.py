"""Evaluate errors of an observed action at its next readback, before revising another choice."""
from collections import Counter, defaultdict
import math
from statistics import fmean
from jump_witness import flag, COUNTERS
from threat_stream import require

OPTIONS=("engine","last","aligned","clock","feedback")
LIMIT=.12


def gap(previous,now):
    if previous is None or now is None:return "end"
    if now["t"]!=previous["t"]+1:return "interrupted"
    if any(now[k]!=previous[k] for k in ("room","version","player","epoch","form")):return "changed"
    if now["sampled"]!=262143 or now["held"]!=previous["key"]:return "readback"
    if not all(x["body_live"] and flag(x,"seen")for x in (previous,now)):return "inactive"
    return None


def scale(r):
    if not r or not r.get("has_animation"):return None
    x=r["animation"]*60.
    require(math.isfinite(x) and x>=0,"animation time")
    return 1. if abs(x-1)<=.000001 else x


def estimate(previous,now,earlier,current,nominal,model):
    """Only the present and one completed transition are arguments."""
    origin=(now["x"],now["y"]);standard=(nominal["x"],nominal["y"])
    rate=scale(current);before=scale(earlier)
    can_continue=gap(previous,now)is None
    same=can_continue and previous["key"]==now["key"] and now["key"] in (0,1,2)
    last=(2*now["x"]-previous["x"],2*now["y"]-previous["y"])if can_continue else standard
    aligned=last if same else standard
    adjust=bool(can_continue and rate is not None and 0<=rate<=1 and nominal["floor"]<0 and
                not nominal["flags"]&3)
    clock=standard
    if adjust and rate!=1:
        vertical=max(-25/60,now["vy"]/60-rate*model["g"])
        clock=(origin[0]+(standard[0]-origin[0])*rate,origin[1]+vertical*rate)
    clear=bool(same and not any(flag(x,"ground") or x["wall"]or x["roof"]or x["evade"]for x in (previous,now))
         and all(previous[k]==now[k]for k in COUNTERS))
    update=False;continued=clock
    if clear and adjust and before and now["key"]in (1,2):
        side=1 if now["key"]==2 else -1
        speed=side*(now["x"]-previous["x"])/before
        if 0<speed<=2*model["air"]:
            update=True
            continued=(now["x"]+side*speed*rate,clock[1])
    return dict(held=same,prior=can_continue,rate=rate,changed=rate is not None and abs(rate-1)>.10,
       updated=update,eligible=adjust,contact=bool(now["wall"]or now["roof"]),
       points=dict(engine=standard,last=last,aligned=aligned,clock=clock,feedback=continued))


def errors(estimate,actual):
    q={}
    for key,(x,y)in estimate["points"].items():
        dx=abs(x-actual["x"]);dy=abs(y-actual["y"])
        q[key]=dict(x=dx,y=dy,d=math.hypot(dx,dy))
    return q


def association(rows,key):
    confusion=Counter()
    changed=Counter()
    for r in rows:
        if r["follow"]is None:continue
        signal=r["residual"][key]["d"]>LIMIT
        y=r["follow"]
        for field in ("rejected","new","different"):
            name=field+"_"+("over"if signal else "under")
            confusion[name]+=1
            if y[field]:changed[name]+=1
    return {k:dict(n=n,yes=changed[k])for k,n in sorted(confusion.items())}


def score(samples):
    if not samples:return dict(n=0)
    result={}
    for key in OPTIONS:
        f=[v["residual"][key] for v in samples]
        dist=sorted(v["d"] for v in f)
        groups=defaultdict(list)
        for v in samples:groups[v["session"],v["start"]].append(v["residual"][key]["d"])
        result[key]=dict(x=fmean(v["x"] for v in f),y=fmean(v["y"]for v in f),mean=fmean(dist),
            p95=dist[math.ceil(.95*len(dist))-1],over=sum(z>LIMIT for z in dist),
            window_mean=fmean(fmean(z)for z in groups.values()),link=association(samples,key))
    return dict(n=len(samples),windows=len(groups),by_method=result)


def report(rows):
    visible=[r for r in rows if r["observed"]]
    cuts={"all":visible,"turn":[r for r in visible if not r["held"]]}
    for name in ("held","changed","eligible","updated","contact"):
        cuts[name]=[r for r in visible if r[name]]
    cuts["nominal"]=[r for r in visible if r["rate"]==1]
    cuts["stable_target"]=[r for r in visible if r["follow"]and not r["follow"]["moved"]]
    cuts["moving_target"]=[r for r in visible if r["follow"]and r["follow"]["moved"]]
    return dict(offers=len(rows),failed=dict(Counter(r["why"]for r in rows if not r["observed"])),
        groups={k:score(v)for k,v in cuts.items()})


def evaluate(tag,frames,clocks,entries,events):
    require(len(frames)==len(clocks)and all(x["t"]==y["t"]and x["room"]==y["room"] and
            x["unity"]==y["unity"]for x,y in zip(frames,clocks,strict=True)),"clock alignment")
    table={e["t"]:e for e in entries}
    result=[]
    for event in events:
        start=event["t"]
        seq=event["methods"]["feedback"]["log"]
        for j in range(event["bounds"]["n"]):
            t=start+j;raw=table[t];action=frames[t]
            previous=frames[t-1] if t else None
            at=clocks[t];earlier=clocks[t-1]if t else None
            control=raw["predictions"]["hold"][0]
            require(control["key"]==action["key"]and 0<=action["key"]<=2,"on action")
            pred=estimate(previous,action,earlier,at,control,raw["parameters"])
            next_frame=frames[t+1] if t+1<len(frames)else None
            reason=gap(action,next_frame)
            prior=None
            if j+1<len(seq):
                x,y=seq[j],seq[j+1]
                require(x["chosen"]and x["chosen"]["key"]==action["key"]and
                  (control["x"],control["y"])==tuple(x["chosen"]["path"][0][1:])and
                  y["when"]==t+1 and y["tried"],"continuation alignment")
                prior=dict(rejected=not bool(y["suffix"]),new=bool(y["chosen"]and not y["kept"]),
                       different=bool(y["chosen"]and y["chosen"]["key"]!=y["actual"]),moved=y["target"]!=x["target"])
            entry=dict(session=tag,start=start,t=t,observed=not reason,why=reason,follow=prior,**pred)
            if reason is None:
                entry["residual"]=errors(pred,next_frame)
                if prior:
                    require(abs(entry["residual"]["engine"]["d"]-seq[j+1]["deviation"])<.0001,"consistent readback")
            result.append(entry)
    require(len(table)==len(entries)==len(result)and set(table)=={r["t"]for r in result},"all positions")
    return result
