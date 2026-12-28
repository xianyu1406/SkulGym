"""Distinguish three observation boundaries for a dash. They need not coincide."""
from __future__ import annotations

import collections
import statistics
import struct

from air_handover import read_table, usable, FULL, digest

BUTTON=32
LIMIT=60


def phase(t, states, tape):
    r=states.get(t)
    q=dict(t=t,key=tape[t])
    if r is None:return dict(**q,status="no_state")
    if not usable(r):return dict(**q,status="unavailable")
    q.update(form=r["head"],room=int(r["room"]),version=int(r["version"]),ground=r["ground"]=="1",
             ready=r["dash"]=="1",facing=int(r["facing"]),held=int(r["held"]),vy=float(r["vy"]),
             old_evade=r["evade"]=="1",old_action=r["action"])
    x=float(r["x"]);y=float(r["y"])
    evasion=movement=still=touch=contact=other=damage=None
    shift=[];height=[];post=[]
    previous=r
    i=0
    reason="limit"
    for k in range(1,LIMIT+1):
        v=states.get(t+k)
        if v is None:
            reason="end" if t+k>=len(tape) else "gap"
            break
        if v["room"]!=r["room"] or v["version"]!=r["version"]:
            reason="scene"
            break
        if v["head"]!=r["head"]:
            reason="switch"
            break
        if not usable(v)or int(v["held"])!=tape[t+k-1]or int(v["sampled"])!=FULL:
            reason="unverified"
            break
        if k==1 and v["evade"]!="1"and v["action"]!="Dash":
            reason="not_active"
            break
        if k>1 and tape[t+k-1]&BUTTON and not tape[t+k-2]&BUTTON:
            reason="repeat"
            break
        i=k
        if contact is None and any(v[m]=="1"for m in ("left","right","ceiling")):contact=k
        if other is None and tape[t+k-1] & ~(3|BUTTON):other=k-1
        if damage is None and float(v["damageTaken"])>float(r["damageTaken"]):damage=k
        landed=v["ground"]=="1"
        if touch is None and landed:touch=k
        if evasion is None and v["evade"]!="1":evasion=k-1
        if movement is None and v["action"]!="Dash":movement=k-1
        if still is None and (landed or abs(float(v["y"])-float(previous["y"]))>.005 or abs(float(v["vy"]))>.05):
            still=k-1
        shift.append((float(v["x"])-x)*q["facing"])
        height.append(float(v["y"])-y)
        post.append([int(v["mask"]),int(v["facing"])])
        previous=v
        if evasion is not None and movement is not None and (still is not None or q["ground"]):
            reason="finished"
            break
    return dict(**q,status=reason,through=i,evasion=evasion,action=movement,suspended=still,
                grounded_at=touch,obstacle=contact,other_input=other,hurt=damage,
                x=shift,y=height,post=post)


def clean(q,flight=False):
    if q["status"]!="finished" or not q["ready"] or q["old_evade"] or q["old_action"]=="Dash":
        return False
    if q["facing"] not in (-1,1) or q["obstacle"] or q["hurt"] or q["other_input"] is not None:
        return False
    if min(q["evasion"],q["action"])<1:return False
    return (not q["ground"] and q["grounded_at"] is None and q["suspended"] is not None) if flight else True


def estimate(lengths):
    seq=sorted(lengths[-5:])
    n=len(seq)
    if n==0:return 14
    m=seq[n//2]
    return round((m*n+14*(3-n))/3) if n<3 else m


def predict(trials):
    seen=collections.defaultdict(list)
    checks=[];last=-1
    for v in trials:
        if v["t"]<=last:raise ValueError("clock")
        last=v["t"]
        if "form"not in v:continue
        key=v["form"]
        old=[q for q in seen[key] if q["t"]+q["through"]<last]
        pred={s:estimate([r[s]for r in old])for s in ("evasion","action")}
        if clean(v,True):
            checks.append(dict(t=last,form=key,n=len(old),history=[q["t"]for q in old[-5:]],
                       observed=v["suspended"],evasion=pred["evasion"],action=pred["action"]))
        if clean(v):seen[key].append(v)
    return checks


def sample(folder,route):
    path=folder/"steering.tsv"
    if digest(path)!=route["files"]["steering.tsv"] or digest(folder/"actions.bin")!=route["files"]["actions.bin"]:
        raise ValueError("source binding")
    tape=[a[0]for a in struct.iter_unpack("<I",(folder/"actions.bin").read_bytes())]
    ticks=[t for t,k in enumerate(tape)if k&BUTTON and (not t or not tape[t-1]&BUTTON)]
    keep={i for t in ticks for i in range(t,t+LIMIT+1)}
    rows={};last=-1
    for v in read_table(path):
        i=int(v["tick"])
        if not last<i<len(tape)or int(v["mask"])!=tape[i]:raise ValueError("action clock")
        last=i
        if i in keep:rows[i]=v
    trials=[phase(t,rows,tape)for t in ticks]
    landing=[]
    for r in route["proposals"]:
        if r["status"]=="unbound":continue
        t=r["t"];n=r["age"];end=t+n
        landing.append(dict(t=t,age=n,form=r["form"],op=r["op"],terrain=r["terrain"],
          first=r["horizon"],delta=r["delay"],strict=r["strict"],status=r["status"],
          revisions=r["revisions"],ceiling=bool(r["ceiling"]),hurt=r["hurt"],
          dashes=[j-t for j in ticks if t<=j<end],second=any((tape[j]&16 and not tape[j-1]&16)for j in range(t+1,end)),
          complete=r["touch"] is not None,stayed=r["same_form"]))
    return dict(total=len(tape),events=trials,predictions=predict(trials),landing=landing)


def evaluate(records):
    valid=[v for r in records for v in r["events"]]
    airborne=[v for v in valid if v.get("ground") is False]
    clean_air=[v for v in valid if clean(v,True)]
    forecast=[v for r in records for v in r["predictions"]]
    landed=[v for r in records for v in r["landing"]]
    def errors(rows):
        result=dict(n=len(rows))
        for c in ("evasion","action"):
            e=[abs(x[c]-x["observed"]) for x in rows]
            result[c]=dict(exact=e.count(0),small=sum(v<=1 for v in e),mae=statistics.fmean(e)if e else None)
        return result
    def flights(items):
        return dict(n=len(items),outcomes=dict(collections.Counter(r["status"]for r in items)),
              hits=sum(x["delta"]is not None for x in items),
              dashes=sum(bool(x["dashes"])for x in items),late13=sum(x["delta"]==13 for x in items),
              two_jumps=sum(x["second"] for x in items),ceiling=sum(x["ceiling"]for x in items),
              good=sum(x["delta"] is not None and abs(x["delta"])<=2 for x in items),
              mean_error=statistics.fmean(abs(x["delta"]) for x in items if x["delta"] is not None) if any(x["delta"] is not None for x in items) else None)
    jumps=[z for z in landed if z["op"]==1]
    strict=[z for z in jumps if z["strict"]]
    def forms(rows):
        return [dict(role=k,n=len(vals),median_hold=statistics.median(z["suspended"]for z in vals),
            median_avoid=statistics.median(z["evasion"]for z in vals),median_action=statistics.median(z["action"]for z in vals))
                for k,vals in ((k,[z for z in rows if z["form"]==k])for k in sorted(set(v["form"]for v in rows)))]
    return dict(n=len(valid),statuses=dict(collections.Counter(v["status"]for v in valid)),air=len(airborne),
       air_status=dict(collections.Counter(v["status"]for v in airborne)),clean=len(clean_air),roles=forms(clean_air),
       prior=errors(forecast),available=errors([v for v in forecast if v["n"]>0]),warm=errors([v for v in forecast if v["n"]>=3]),
       direct=errors([dict(observed=q["suspended"],evasion=q["evasion"],action=q["action"])for q in clean_air]),
       jumps=flights(jumps),strict=flights(strict),with_dash=flights([r for r in strict if r["dashes"]]),
       without_dash=flights([r for r in strict if not r["dashes"]]),late13=flights([v for v in strict if v["delta"]==13]))
