"""Measure signed speed errors only after binding a concrete request to a real ground departure."""
from __future__ import annotations

from collections import Counter,defaultdict
from bisect import bisect_right
import math
import statistics
import struct

from air_handover import read_table
from observation_packets import REQUEST, sign
from plan_layers import walk_speeds
from streamed_guidance import repeated
from jump_witness import binary, rise, flag, difference, require

INTERVALS=(6,12,24)


def measured_dynamics(path):
    earlier, stats=walk_speeds(path)
    data=path.read_bytes()
    cursor=12
    for v in earlier:
        length,=struct.unpack_from("<i",data,cursor)
        cursor+=4
        header=REQUEST.size+8
        count,=struct.unpack_from("<i",data,cursor+header)
        offset=header+4+max(0,count)*4
        require(-1<=count<=256 and offset+40<=length,"extra")
        values=struct.unpack_from("<6f4i",data,cursor+offset)
        require(all(math.isfinite(q) for q in values) and values[0]==v["walk"] and
                min(values[:4])>0,"real dynamics")
        v.update(air=values[1],lift=values[2],gravity=values[3],dash_age=values[7],
                 observations=values[8],jumps=values[9])
        cursor+=length+32
    require(cursor+32==len(data),"exact dynamics")
    return earlier,stats


def launch(guidance,states,frames,t,start,plan):
    a=states.get(t)
    if not a:
        return "unobserved"
    if (int(a["room"])!=start["room"] or int(a["version"])!=start["version"] or
          int(guidance["source"])!=start["start"] or int(guidance["target"])!=plan["target"]
          or int(guidance["op"])!=plan["action"] or a["head"]!=states[start["tick"]]["head"]):
        return "different_order"
    f=frames[t]
    if not flag(f,"ground") or int(a["from"])!=start["start"]:
        return "off_deck"
    if int(guidance["after"])&16==0:
        return "no_jump_proposed"
    if not rise(f) or f["key"]&8 or (f["key"]&59)!=int(guidance["after"]):
        return "overridden_or_held"
    if t+1>=len(frames):
        return "end"
    b=frames[t+1]
    if (b["held"]!=f["key"] or not flag(b,"seen") or b["room"]!=f["room"] or b["player"]!=f["player"]
            or b["epoch"]!=f["epoch"]):
        return "unavailable"
    if difference(b,f)!={"ground_jump":1} or flag(b,"ground"):
        return "not_confirmed"
    return "launched"


def match(rows, states, frames, calls, plans):
    times=[q["tick"]for q in rows]
    future=defaultdict(list)
    for t,v in sorted(calls.items()):
        if int(v["age"])!=0 or int(v["op"])!=1:
            continue
        i=bisect_right(times,t)-1
        if i>=0 and t-times[i]<36:
            future[i].append((t,v))
    outcomes=[]
    for j,(r,v)in enumerate(zip(rows,plans,strict=True)):
        t=r["tick"]
        require(v["t"]==t and r["start"]==v["start"] and r["version"]==v["version"]and
                v["walk"]==r["walk"],"time alignment")
        seq=v["arms"][0]["legs"]
        base=dict(origin=t,index=j,modified=v["measured"]["first"],starts=len(future[j]))
        if not seq or seq[0]["action"]!=1:
            base["reason"]="not_jump" if seq else "not_planned"
        elif t not in states:
            base["reason"]="no_start"
        elif not future[j]:
            base["reason"]="no_attempt_before_refresh"
        else:
            offered,g=future[j][0]
            status=launch(g,states,frames,offered,r,seq[0])
            base.update(reason=status,t=offered,waiting=offered-t,identity=r,first=seq[0],
                        next_query=times[j+1]if j+1<len(times)else len(frames))
        outcomes.append(base)
    active=[g["t"]for g in outcomes if g["reason"]=="launched"]
    require(len(active)==len(set(active)),"one departure per observation")
    return outcomes


def assess_step(a,b,before,after,key,denominator,heading):
    direction=sign(key)
    dx=(float(b["x"])-float(a["x"]))*heading
    flags=[]
    if not direction:flags.append("zero")
    elif direction!=heading:flags.append("turn")
    if key&~19:flags.append("additional_input")
    if a["evade"]=="1" or b["evade"]=="1"or key&32:flags.append("dash")
    if float(b["damageTaken"])>float(a["damageTaken"]):flags.append("hurt")
    if any(int(r[k])for r in (a,b)for k in ("left","right")):flags.append("wall")
    if int(a["ceiling"])or int(b["ceiling"]):flags.append("ceiling")
    if abs(float(a["dt"])-1/60)>1e-4 or abs(float(b["dt"])-1/60)>1e-4:flags.append("clock")
    require(before["key"]==key and after["held"]==key and denominator>0,"action chronology")
    return dict(dx=dx,predicted=denominator,ratio=dx/denominator,horizontal=direction,flags=flags,
                action=a["action"],key=key,vy=float(a["vy"]),vx=float(a["vx"]))


def window(steps,limit,heading):
    if not heading:
        return dict(scope="no_heading")
    if len(steps)<limit:
        return dict(scope="short")
    use=steps[:limit]
    observed=math.fsum(v["dx"]for v in use)
    expected=math.fsum(v["predicted"]for v in use)
    scale=observed/expected
    mask=Counter(s for v in use for s in v["flags"])
    active=Counter(v["action"] for v in use if v["action"])
    return dict(scope="clean"if not mask else"mixed",ratio=scale,flags=dict(mask),activity=dict(active),
                expected=expected,observed=observed,continuous=all(v["horizontal"]==heading for v in use),
                all_low=all(v["ratio"]<.965 for v in use),all_high=all(v["ratio"]>1.035 for v in use),
                low=sum(v["ratio"]<.965 for v in use),high=sum(v["ratio"]>1.035 for v in use),
                first=use[0]["ratio"],later=math.fsum(v["dx"]for v in use[1:])/math.fsum(v["predicted"]for v in use[1:]),
                reversed=sum(v["ratio"]<0 for v in use),skill=any(s not in ("Jump","DoubleJump","Fall","Move","Idle")for s in active))


def trace(q,states,frames):
    t=q["t"];origin=q["identity"]
    a=states[t];initial=frames[t];direction=sign(initial["key"])
    steps=[];stop="window";where=None
    for i in range(t,min(t+120,len(frames))):
        if i+1>=len(frames):
            stop="end";break
        x=states.get(i);y=states.get(i+1)
        if not x or not y:
            stop="missing";break
        old,new=frames[i:i+2]
        if any(y[k]!=a[k]for k in ("head","version","room"))or any(new[k]!=initial[k]for k in ("player","epoch","room")):
            stop="boundary";break
        if (new["held"]!=old["key"]or int(y["held"])!=old["key"]or int(y["sampled"])!=262143 or
            y["actorReady"]!="1"or y["inputLock"]!="0"or not flag(new,"seen")):
            stop="inactive";break
        den=origin["walk" if i==t else "air"]
        steps.append(assess_step(x,y,old,new,old["key"],den,direction))
        if flag(new,"ground"):
            where=int(y["from"])
            if where<0:stop="unknown_landing"
            elif where==origin["start"]:stop="return"
            elif where==q["first"]["target"]:stop="arrived"
            else:stop="other"
            break
        if i+1>=q["next_query"]:
            stop="new_request";break
    return dict(t=t,form=a["head"],direction=direction,prior=sign(initial["held"]),
           speed=float(a["vx"])*direction,phase=a["action"],count=len(steps),stop=stop,land=where,
           windows={str(k):window(steps,k,direction)for k in INTERVALS},steps=steps)


def episode(play,plans,prices):
    raw=[i[0]for i in struct.iter_unpack("<i",(play/"actions.bin").read_bytes())]
    data,h=measured_dynamics(play/"all-ground.bin")
    frames=list(binary(play/"jump-events.bin",{}))
    require(len(raw)==len(frames)==24000 and
        all(j==f["t"] and raw[j]==f["key"]for j,f in enumerate(frames)),"full tape")
    steering={int(v["tick"]):v for v in read_table(play/"steering.tsv")}
    stages={int(v["tick"]):v for v in read_table(play/"key-stages.tsv")}
    commands=list(read_table(play/"guide-commands.tsv"))
    _,meta=repeated(commands,steering,raw,stages)
    guided={int(v["tick"]):v for v in commands}
    outcomes=match(data,steering,frames,guided,plans)
    for item,price in zip(outcomes,prices,strict=True):
        require(item["origin"]==price["t"]and item["index"]==price["index"],"earlier treatment")
        score=price.get("stress") if price["entered"] else None
        item.update(stress=sum(score["original"][:2])<2 if score else None,
                    direction_low=not score["original"][0] if score else None)
        if item["reason"]=="launched":
            item.update(trajectory=trace(item,steering,frames))
    return dict(records=outcomes,audit=h,duplicated=meta["extra"],commands=len(commands),instructions=len(guided))


def measures(windows):
    values=sorted(r["ratio"] for r in windows)
    out=dict(n=len(values))
    if not values:
        return out
    out.update(minimum=values[0],maximum=values[-1],p05=values[math.ceil(len(values)*.05)-1],
            p95=values[math.ceil(len(values)*.95)-1],median=statistics.median(values),
            mean=statistics.fmean(values),error=statistics.fmean(abs(i-1)for i in values),
            below=sum(q<.965 for q in values),above=sum(q>1.035 for q in values),
            extreme_lower=sum(q<.94 for q in values),extreme_upper=sum(q>1.06 for q in values),
            sustained_lower=sum(w["all_low"] for w in windows),sustained_upper=sum(w["all_high"] for w in windows),
            first_lower=sum(w["first"]<.965 for w in windows),later_lower=sum(w["later"]<.965 for w in windows),
            reversed=sum(bool(w["reversed"])for w in windows),
            exclusions=dict(Counter(label for w in windows for label in w["flags"])))
    return out


def summary(items):
    stage=[v for v in items if v["reason"]=="launched"]
    def reaches(rows):
        events=[r["trajectory"]for r in rows]
        return dict(n=len(rows),stops=dict(Counter(q["stop"]for q in events)),
            heading=dict(Counter("same"if q["prior"]==q["direction"]and q["prior"] else "opposite" if q["prior"]*q["direction"]<0 else "zero" for q in events)),
            samples=[r["identity"]["observations"]for r in rows],
            early=measures([r["windows"]["12"]for r in events if r["windows"]["12"]["scope"]=="clean"]))
    windows={}
    for k in INTERVALS:
        data=[r["trajectory"]["windows"][str(k)]for r in stage]
        valid=[q for q in data if q["scope"]=="clean"]
        present=[q for q in data if "ratio"in q]
        windows[str(k)]=dict(status=dict(Counter(q["scope"]for q in data)),primary=measures(valid),
            all=measures(present),same_direction=measures([q for q in present if q["continuous"]]),
            stable_action=measures([q for q in valid if not q["skill"]]))
    return dict(n=len(items),reasons=dict(Counter(v["reason"] for v in items)),all=reaches(stage),windows=windows,
        flagged=reaches([v for v in stage if v["stress"]]),unflagged=reaches([v for v in stage if v["stress"] is False]),
        changed=reaches([v for v in stage if v["modified"]]),stable=reaches([v for v in stage if not v["modified"]]),
        older_orders=dict(Counter(v["reason"]for v in items if v["modified"])))
