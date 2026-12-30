"""Replay only observed, continuous prefixes. Stop before consuming a state after a changed command."""
from collections import Counter
import io
import math
import statistics
import struct

from airborne_repair import condition, controls, load, cut
from airborne_snapshot import OBS, DANGER, surface, consume
from flight_projection import INPUT
from threat_stream import stream, bits, require
from air_handover import read_table
from air_course import arm


def terminal(first,prior,now):
    gap=cut(prior,now)
    if gap:
        return gap
    if now["ground"]:return "landed"
    if first["actor"]!=now["actor"]:return "different_actor"
    if not now["requested"] or any(now[k]!=first[k]for k in ("source","target","to")):
        return "different_request"
    if condition(now)!="available":
        return condition(now)
    return None


def scope(offers,rows,n):
    intervals=[];covered=set()
    for event in offers:
        t=event["t"]
        first=rows[t]
        require(first["planStage"]==4 and condition(first)=="available","known notification")
        stop="window";length=0
        for j in range(24):
            i=t+j
            if i>=n:
                stop="end";break
            if j:
                end=terminal(first,rows[i-1],rows.get(i))
                if end:
                    stop=end;break
            require(i not in covered,"overlapping selection")
            covered.add(i);length+=1
        require(length>0,"empty forward interval")
        intervals.append(dict(begin=t,n=length,stop=stop))
    return intervals,covered


def packets(play,old,existing):
    rows,n=load(play,("jump-events.bin","availability.bin","outcomes.tsv"))
    intervals,focus=scope(existing["current"],rows,n)
    control={int(x["tick"]):x for x in read_table(play/"steering.tsv")if int(x["tick"])in focus}
    extra={v["t"]:v for v in stream(play/"threat-inputs.bin",{}) if v["t"]in focus}
    blocks,maps=surface(play)
    past=io.BytesIO(old)
    begin=struct.pack("<8sii",b"SGAPRE01",n,len(maps))+blocks
    require(past.read(len(begin))==begin,"same geometry and frame count")
    out=io.BytesIO()
    out.write(begin)
    initial={x["t"]for x in existing["current"]}
    offered=[]
    for t in range(n):
        body=past.read(INPUT.size)
        require(len(body)==INPUT.size and INPUT.unpack(body)[0]==t,"original causal step")
        out.write(body)
        marked,=consume(past,"<B")
        require(marked==int(t in initial),"original request")
        reference=None
        if marked:
            start=past.tell()
            event=consume(past,OBS)
            require(0<=event[-1]<=80,"geometry length")
            past.seek(event[-1]*DANGER.size,1)
            reference=old[start:past.tell()]
        out.write(struct.pack("<B",t in focus))
        if t not in focus:
            continue
        snapshot=control[t]
        state=rows[t]
        w=extra[t]
        first=controls(state)
        visible=bits(w,"collected")
        require(w["held"]==state["held"] and w["key"]==state["mask"] and
                state["mask"]==int(snapshot["mask"]) and first["cause"]=="available","movement authority")
        aim=float(snapshot["land"]);gx=float(snapshot["goalX"])
        require(math.isfinite(aim) and math.isfinite(gx),"known target")
        proposal=OBS.pack(state["source"],state["target"],state["to"],aim,gx,state["version"],
            state["mask"],first["next_jump"],first["possible_dash"],visible,len(w["risk"]))
        proposal+=b"".join(DANGER.pack(*v) for v in w["risk"])
        if marked:
            require(proposal==reference,"unchanged initial proposals")
        out.write(proposal)
        offered.append(dict(t=t,current=state["mask"],source=state["source"],target=state["target"],
            goal=state["to"],jump=first["next_jump"],dash=first["possible_dash"],known=visible,
            hazards=len(w["risk"]),x=state["x"],y=state["y"],ceiling=state["ceiling"]))
    require(past.tell()==existing["prefix"] and len(focus)==len(offered),"existing sample boundary")
    # The original retrospective comparison is replaced by a one-step read of the
    # already available command. Future data never enter an alternate plan.
    out.write(struct.pack("<i",len(offered)))
    for q in offered:
        out.write(struct.pack("<iii",q["t"],1,q["current"]))
    return out.getvalue(),dict(n=n,current=offered,
         truth=[dict(t=q["t"],buttons=[q["current"]])for q in offered],windows=intervals)


def decode(blob,q):
    h=io.BytesIO(blob)
    require(consume(h,"<i")== (4,),"number of alternatives")
    paths={}
    for _ in range(4):
        hold,=consume(h,"<i")
        require(hold in (0,1,3,6) and hold not in paths,"distinct prefix")
        result=arm(h,2,q)
        for op in result["rows"]:
            if hold and op["age"]>0:
                require(op["key"]==q["current"],"initial movement")
            if any(0<=op[k]<hold for k in ("jump","dash")):
                require(not op["valid"],"no earlier extra action")
        if result["selected"]:
            require(all(s[0]==q["current"]for s in result["trajectory"][:hold]),"preserved interval")
        paths[hold]=result
    require(not h.read(1),"incomplete reader")
    return paths


def cost(q):
    p=q["summary"]
    return dict(steps=p["used"],us=p["elapsed"],visits=p["tested"],limited=p["exhausted"])


def compare(initial,targets):
    free=targets[0]["selected"]
    current=initial["current"]
    stats={}
    for age,r in targets.items():
        s=r["selected"]
        witness=bool(free and all(v[0]==current for v in targets[0]["trajectory"][:age]))
        found=bool(s)
        stats[str(age)]=dict(found=found,witness=witness,possible=found or witness,
           score=s["score"] if s else None,age=s["age"] if s else None,deck=s["deck"] if s else None,
           difference=s["score"]-free["score"] if s and free else None,expense=cost(r))
    return dict(available=bool(free),different=bool(free and free["key"]!=current),
        original=current,free=free["key"]if free else None,bounds=stats)


def advance(samples,start,length,reason,mode):
    """Check an option's movement only until the first mismatch, inclusive of that decision."""
    require(mode in ("fixed","period","residual","minimal"),"replanning rule")
    advances=[];matched=0;conflict=None;active=None
    end=reason;alt_step=0;normal_step=0;run_start=start
    for age in range(length):
        t=start+age
        world=samples[t]
        actual=world["state"]
        drift=0.;predicted_landing=False
        if active is not None:
            p=t-run_start
            predicted_landing=p>=len(active["trajectory"])
            if p>0 and not predicted_landing:
                step=active["trajectory"][p-1]
                drift=math.hypot(actual["x"]-step[1],actual["y"]-step[2])
        alarm = mode in ("residual","minimal") and (drift>.12 or predicted_landing)
        refresh=bool(active is None or mode!="fixed" and t-run_start>=6 or alarm)
        if refresh:
            previous=active["selected"]["deck"] if active else None
            source=world["alternatives"][0]
            selected=source["selected"]
            normal_step+=source["summary"]["used"]
            intervention=bool(selected and selected["key"]!=actual["current"] and mode=="minimal")
            rec=dict(t=t,delay=age,drift=drift,prior=previous,alarm=alarm,checked=intervention,
                     primary=cost(source),extra=None,replaced=False)
            if intervention:
                limited=world["alternatives"][1]
                alt_step+=limited["summary"]["used"]
                rec["extra"]=cost(limited)
                if limited["selected"] is not None:
                    rec["replaced"]=True
                    source=limited;selected=limited["selected"]
            rec["deck"]=selected["deck"]if selected else None
            rec["first"]=selected["key"]if selected else None
            rec["new_deck"]=previous is not None and selected is not None and selected["deck"]!=previous
            rec["reached"]=selected is not None and selected["deck"]==actual["target"]
            advances.append(rec)
            if selected is None:
                end="no_plan"
                break
            active=source;run_start=t
        if t-run_start>=len(active["trajectory"]):
            end="predicted_landing"
            break
        hypothetical=active["trajectory"][t-run_start][0]
        if hypothetical!=actual["current"]:
            conflict=dict(t=t,at=age,old=actual["current"],suggested=hypothetical,
                permitted=bool((not hypothetical&16 or actual["jump"]) and (not hypothetical&32 or actual["dash"])),
                current_plan=run_start)
            end="different"
            break
        matched+=1
    require(matched<=length and normal_step+alt_step<=len(advances)*72000,"overrun")
    return dict(applicable=advances[0]["deck"]is not None,calls=advances,
        prefix=matched,change=conflict,stop=end,normal_work=normal_step,extra_work=alt_step)


METHODS=("fixed","period","residual","minimal")


def summarize(examples):
    scores={}
    for style in METHODS:
        traces=[v["replay"][style] for v in examples]
        calls=[e for v in traces for e in v["calls"]]
        summarized={}
        for measure in ("normal_work","extra_work","prefix"):
            values=[x[measure]for x in traces]
            summarized[measure]=dict(total=sum(values),mean=statistics.fmean(values)if values else None,
               high=max(values,default=None))
        scores[style]=dict(n=len(traces),issued=sum(t["applicable"]for t in traces),
           reasons=dict(Counter(d["stop"] for d in traces)),
           recalculated=sum(len(z["calls"])>1 for z in traces),count=len(calls),
           alarm=sum(z["alarm"]for z in calls),changes=sum(z["new_deck"]for z in calls),
           primary_altered=sum(z["new_deck"] for z in calls if z["alarm"]),
           constrained=sum(z["checked"]for z in calls),preserved=sum(z["replaced"]for z in calls),
           time_us=sum(z["primary"]["us"] for z in calls)+sum(z["extra"]["us"] for z in calls if z["extra"]),
           conflict=sum(z["change"]is not None for z in traces),
           immediate=sum(z["change"]is not None and z["change"]["at"]==0 for z in traces),
           later=sum(z["change"]is not None and z["change"]["at"]>0 for z in traces),
           invalid=sum(z["change"]is not None and not z["change"]["permitted"] for z in traces),
           **summarized)
    compare0={}
    for n in ("1","3","6"):
        existing=[z["before"] for z in examples if z["before"]["available"]]
        changed=[z for z in existing if z["different"]]
        compare0[n]=dict(had=len(existing),affected=len(changed),found=sum(z["bounds"][n]["found"] for z in existing),
          witnessed=sum(z["bounds"][n]["witness"] for z in existing),
          preserved=sum(z["bounds"][n]["possible"] for z in existing),
          alternatives=sum(z["bounds"][n]["possible"] for z in changed),
          recovered=sum(not z["before"]["available"] and z["before"]["bounds"][n]["found"]for z in examples))
    return dict(n=len(examples),per=compare0,methods=scores)
