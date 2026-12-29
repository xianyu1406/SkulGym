"""Quantify the timing of observed activation without granting control of an actor."""
from __future__ import annotations
import struct
from collections import Counter
from moving_exposure import segments,touches,jump
from threat_stream import stream,bits,require
from visible_motion import box_projection,at_point
from joint_evidence import distribution


def f(x):return struct.unpack("<f",struct.pack("<f",x))[0]


def old_projection(frame):
    """Diagnostic reconstruction of the first existing alarm branch only."""
    if bits(frame,"evading") or bits(frame,"invulnerable"):return None
    px,py,w,h=(frame[k] for k in ("x0","y0","width","height"))
    high=f(f(py+h)+f(.08));low=f(py-f(.22))
    right=f(f(px+w)+f(.14));left=f(f(px-w)-f(.14))
    for box in frame["box"]:
        uid,_,x,y,m,n,u,v,active=box
        if not active and v>f(-.13) and abs(u)<f(.18):continue
        if v>f(.12)and abs(u)<f(.04):continue
        for age in range(1,7):
            vx,vy=f(age*u),f(age*v)
            if f(x+vx)>right or f(m+vx)<left or f(y+vy)>high or f(n+vy)<low:continue
            return dict(id=uid,at=age,observed=bool(active))
    return None


def estimate(frame,previous):
    output=dict(current=bool(frame["moving"]&2),common=False,linear=False,active=False,prior=False)
    earlier={b[0]:b for b in previous["box"]}if previous else {}
    current=frame["box"]
    comparable=bool(current) and all(b[0]in earlier for b in current)
    legacy=old_projection(frame)
    output["projection_only"]=legacy is not None
    for j in range(1,7):
        output["common"] |= any(at_point(b,j,frame)for b in frame["risk"])
        for shape in current:
            if at_point(box_projection(shape),j,frame,margin=False):
                output["linear"]=True
                if shape[-1]:output["active"]=True
            if shape[0]in earlier:
                old=earlier[shape[0]]
                dx=(shape[2]+shape[4]-old[2]-old[4])*.5
                dy=(shape[3]+shape[5]-old[3]-old[5])*.5
                q=(*shape[:6],dx,dy,shape[8])
                if at_point(box_projection(q),j,frame,margin=False):
                    output["prior"]=True
    return output,legacy,comparable


def projected_at(rows,t,incident,spans):
    r=rows[t];sample={b[0]for b in r["box"]};ids=set(sample)
    positives=[];active=[];cause="complete";count=0;lost=0
    for span in range(1,61):
        tick=t+span
        if tick==len(rows):
            cause="end";break
        z=rows[tick]
        if z["room"]!=r["room"]:
            cause="different_room";break
        if not bits(z,"valid") or z["sampled"]!=262143:
            cause="control_unavailable";break
        if z["source"]!=r["source"]:
            cause="source";break
        tracking={b[0]:b for b in z["box"]}
        ids.intersection_update(tracking)
        if ids!=sample:
            lost=span;cause="partial_visibility";break
        count=span
        for index in incident.get(tick,[]):
            info=spans[index]
            if info["entity"]not in ids:continue
            active.append([span,index])
            body=tracking[info["entity"]]
            if touches(body,r):
                positives.append([span,index])
    first=positives[0][0]if positives else None
    return dict(through=count,cut=cause,lost=lost,first=first,
                touched=[list(x)for x in positives if x[0]<=6],
                starts=[a[0]for a in active[:1]],first_between_7_15=bool(first and 7<=first<=15),
                first_between_16_60=bool(first and 16<=first<=60))


def case(file):
    clocks={}
    rows=list(stream(file,clocks))
    observed,cycles,active,lookup=segments(rows)
    data=[];counts=Counter()
    valid=[(r["t"],r["room"]) for r in rows if bits(r,"valid")and r["moving"]&1]
    for t,room in valid:
        r=rows[t]
        counts["called"]+=1
        counts["warning"]+=int(bool(r["moving"]&2))
        if not r["source"]or not r["box"]:counts["no_body"]+=1;continue
        old=None
        if t>0 and rows[t-1]["room"]==room and rows[t-1]["source"]==r["source"]and bits(rows[t-1],"valid"):
            old=rows[t-1]
        ideas,legacy,comparable=estimate(r,old)
        if legacy and not ideas["current"]:counts["geometry_not_flagged"]+=1
        if ideas["current"]and not legacy:counts["unknown_branch"]+=1
        if ideas["current"]and legacy:counts["geometry_trigger"]+=1
        use=bool(jump(rows,t))
        outcome=projected_at(rows,t,active,cycles)
        sample=dict(t=t,base=ideas,legacy=legacy,shared_window=comparable,other=bool(r["moving"]&4),dash=use,
               defense=bits(r,"evading")or bits(r,"invulnerable"),ready=bits(r,"ready"),room=room,
               immediate=any(w[-1]and touches(w,r)for w in r["box"]),outcome=outcome)
        data.append(sample)
    return dict(n=clocks["n"],signals=dict(counts),rows=data,phases=len(cycles),range_n=len(observed))


def rates(rows,k):
    tp=fp=tn=fn=0;target=set();got=set();late=Counter()
    for tag,v in rows:
        y=v["outcome"];hit=bool(y["touched"])
        if v["base"][k]:
            if hit:tp+=1
            else:fp+=1
            late["near"]+=int(y["first_between_7_15"])
            late["later"]+=int(y["first_between_16_60"])
            late["full"]+=int(y["through"]==60)
        elif hit:fn+=1
        else:tn+=1
        names={(tag,n)for lag,n in y["touched"]}
        target.update(names)
        if v["base"][k]:got.update(names)
    return dict(n=len(rows),tp=tp,fp=fp,tn=tn,fn=fn,active_periods=len(target),covered_periods=len(got),
           precision=tp/(tp+fp)if tp+fp else None,recall=tp/(tp+fn)if tp+fn else None,delayed=dict(late))


def summary(items):
    linked=[];signals=Counter()
    for group in items:
        signals.update(group["signals"])
        linked.extend((group["tag"],row)for row in group["rows"])
    flags=[(k,d)for k,d in linked if d["base"]["current"]]
    keys=[(k,d)for k,d in flags if d["dash"]]
    full=[(k,d)for k,d in linked if d["outcome"]["through"]>=6 and d["shared_window"]]
    methods=("current","common","linear","active","prior","projection_only")
    results={}
    for label,subset in (("all",full),("unprotected",[(k,r)for k,r in full if not r["defense"]]),
                 ("permitted",[(k,r)for k,r in full if r["ready"]and not r["defense"]]),
                 ("dash",[(k,r)for k,r in full if r["dash"]])):
        results[label]={method:rates(subset,method)for method in methods}
    all_dashes=[v for k,v in keys]
    arms={}
    for group,take in (("geometry",True),("other",False)):
        occupied=[r for r in all_dashes if bool(r["legacy"])==take]
        observed=[r for r in occupied if r["outcome"]["through"]==60]
        arms[group]=dict(count=len(occupied),window=len(observed),also_other=sum(r["other"]for r in occupied),
            full_interval=distribution([r["outcome"]["first"]for r in observed if r["outcome"]["first"]is not None]),
            within6=sum(bool(r["outcome"]["touched"])for r in observed),
            before15=sum(r["outcome"]["first_between_7_15"]for r in observed),
            after15=sum(r["outcome"]["first_between_16_60"]for r in observed))
    return dict(runs=len(items),visible=sum(bool(x["rows"])for x in items),counters=dict(signals),
        n=len(linked),full=len(full),baseline_warnings=len(flags),dash_issued=len(keys),
        censored=dict(Counter(r["outcome"]["cut"]for k,r in linked if r["outcome"]["through"]<6)),
        comparisons=results,delays=arms)
