"""Risk signals, real receiver events and final inputs on one local clock."""
from collections import Counter,defaultdict
import json,math,statistics
from air_handover import read_table,digest
from threat_stream import stream,bits,receipts,require
from visible_motion import segments,velocity_metrics,overlaps
from movement_inputs import inputs
from injury_windows import effects


def receiver(event,frames,log):
    d=event["t"];hits=[h for h in log.get(d,[])if h["amount"]>0 and not h["interior"]]
    if len(hits)!=1:return None,"multiple"if hits else"missing"
    q=hits[0]
    if not math.isclose(q["amount"],event["change"],abs_tol=.0051,rel_tol=1e-5):return None,"amount"
    return q,"linked"


def chronological(frames,event,max_age):
    d=event["t"]
    for age in range(1,min(d,max_age)+1):
        x=frames[d-age]
        if x["room"]!=event["room"]:break
        yield age,x


def defense(frames,event):
    d=event["t"]
    group=list(chronological(frames,event,48))
    attempts=[a for a,b in group if b["key"]&32 and not b["held"]&32]
    active=[a for a,b in group if bits(b,"evading")]
    onset=[a for a,b in group if bits(b,"evading")and b["t"]>0 and
            frames[b["t"]-1]["room"]==b["room"]and not bits(frames[b["t"]-1],"evading")]
    seen=[a for a,b in group if b["key"]&32 and b["t"]+1<len(frames)and frames[b["t"]+1]["held"]==b["key"]]
    if active and active[0]==1:state="active_prior"
    elif active and active[0]<=7:state="ended_within_six"
    elif not attempts:state="no_press"
    elif not any(age<=attempts[0] for age in active):state="no_active_after"
    else:state="other"
    recent=group[:6]
    return dict(press=attempts,active=active,entered=onset,read=seen,classification=state,age=len(group),
        ready=sum(bits(q,"ready")for _,q in recent),invulnerable=sum(bits(q,"invulnerable")for _,q in recent),
        checked=sum(bool(q["moving"])for _,q in recent),warned=sum(bool(q["moving"]&2)for _,q in recent),
        protection=sum(bool(q["protection"])for _,q in recent),accepted=sum(q["cost"]>q["threshold"]for _,q in recent if q["protection"]))


def early(frames,event,record,horizon):
    d=event["t"];items=list(chronological(frames,event,horizon))
    owner=record["owner"]if record else 0;shot=record["shot"]if record else 0
    found=[];identified=[];read=[];boxes=[];matches=[];available=[]
    for age,q in items:
        if q["sequence"]:read.append(age)
        if owner and any(a[0]==owner for a in q["enemy"]):identified.append(age)
        if shot and any(a[0]==shot for a in q["shot"]):found.append(age)
        if owner and q["source"]==owner and q["box"]:boxes.append(age)
        if not bits(q,"collected"):continue
        eligible=False
        for offset in range(max(1,age-2),age+1):
            step=q["t"]+offset
            if step>=len(frames):continue
            observed=frames[step]
            if not bits(observed,"valid")or observed["room"]!=q["room"]:continue
            eligible=True
            z=overlaps(q,observed,offset)
            relevant=z["box"]and owner!=0 and q["source"]==owner
            if z["union"]:
                matches.append(dict(age=age,offset=offset,relevant=relevant,**z))
        if eligible:available.append(age)
    results={k:max([m["age"]for m in matches if m[k]]or[0])for k in ("shared","box","union","active","motion","relevant")}
    return dict(latest={k:(x[0]if x else None)for k,x in
        (("network",read),("source",identified),("projectile",found),("boxes",boxes),("trajectory",available))},
        scene=len(items),max_lead=results,earliest_network=max(read or[0]))


def motion_compare(frames):
    complete=[];excluded=Counter()
    for j in range(0,len(frames),6):
        q=frames[j]
        if not bits(q,"collected"):excluded["not_ready"]+=1;continue
        if j+6>=len(frames):excluded["terminal"]+=1;continue
        positions=frames[j+1:j+7]
        if any(x["room"]!=q["room"] or not bits(x,"valid")for x in positions):
            excluded["gap"]+=1;continue
        result=dict(t=j,hurt=any(x["taken"]>q["taken"]for x in positions),available=bool(q["box"]),
          protected=any(bits(x,"evading")or bits(x,"invulnerable")for x in positions),
          shield=q["shield"],running=any(z[-1]for z in q["box"]))
        for k,poses in (("realized",positions),("fixed",[q]*6)):
            rows=[overlaps(q,pose,i+1)for i,pose in enumerate(poses)]
            result[k]={name:any(x[name]for x in rows)for name in rows[0]}
        complete.append(result)
    sums={}
    for name,rows in (("all",complete),("boxes",[x for x in complete if x["available"]])):
        group=dict(n=len(rows),injury=sum(x["hurt"]for x in rows),observed_active=sum(x["running"]for x in rows))
        for target in ("realized","fixed"):
            group[target]={}
            for var in ("shared","box","union","active","motion"):
                matched=[x for x in rows if x[target][var]]
                group[target][var]=dict(indicated=len(matched),hurt=sum(r["hurt"]for r in matched),
                     no_damage=sum(not r["hurt"]for r in matched),possible_cover=sum(r["protected"]or r["shield"]>0 for r in matched))
        sums[name]=group
    return dict(excluded=dict(excluded),summary=sums,examples=[x for x in complete if x["available"]and (x["hurt"]or x["fixed"]["box"]or x["realized"]["box"])])


def predictions(frames,horizon,field):
    # Keep the original responsibility window. Do not select based on the
    # success of a dodge, movement type, or future motion observability.
    rows=[];n=0;left=0
    for x in frames:
        if not x["sequence"]:continue
        n+=1;j=x["t"]
        if j+horizon>=len(frames)or frames[j+horizon]["room"]!=x["room"]:
            left+=1;continue
        hit=any(y["taken"]>x["taken"]for y in frames[j+1:j+horizon+1])
        rows.append((j,x[field],hit))
    def score(v):
        if not v:return dict(n=0)
        return dict(n=len(v),positive=sum(x[2]for x in v),forecast=statistics.fmean(x[1]for x in v),
             brier=statistics.fmean((x[1]-x[2])**2 for x in v))
    available=[];next_tick=-1
    for item in rows:
        if item[0]>=next_tick:available.append(item);next_tick=item[0]+horizon
    return dict(predictions=n,censored=left,all=score(rows),separated=score(available))
def event_counts(events):
    kinds=Counter(x["attribution"]for x in events);rows={}
    for label,collection in (("all",events),("source_boxes",[x for x in events if x["22"]["latest"]["boxes"]is not None]),
            ("projectile",[x for x in events if x["received"]and x["received"]["shot"]])):
        summary=dict(n=len(collection),issue=dict(Counter(x["defense"]["classification"]for x in collection)),
           known=sum(x["attribution"]=="linked"for x in collection),available_last6=sum(x["defense"]["ready"]>0 for x in collection))
        for h in ["6","9","22"]:
            summary[h]=dict(**{k:sum(x[h]["max_lead"][k]>0 for x in collection)for k in ("shared","union","box","relevant","active","motion")},
                 network=sum(x[h]["latest"]["network"]is not None for x in collection),
                 seen_shot=sum(x[h]["latest"]["projectile"]is not None for x in collection),
                 lead3=sum(x[h]["max_lead"]["union"]>=3 for x in collection),
                 source=sum(x[h]["latest"]["source"]is not None for x in collection))
        rows[label]=summary
    return dict(classification=dict(kinds),groups=rows)


def process(play):
    closure={};frames=list(stream(play/"threat-inputs.bin",closure))
    signals=receipts(play/"hurt-receipts.tsv")
    states=inputs(play);report=json.loads((play/"episode.json").read_bytes())
    require(len(frames)==len(states)==closure["n"]and len(signals)==closure["hits"],"inventory")
    samples=list(segments(frames));measures=velocity_metrics(samples)
    hits=defaultdict(list)
    for event in signals:hits[event["t"]+1].append(event)
    damage=[];incidents=[]
    for e in effects(states,report["end"]):
        if e["change"]<=0:continue
        rec,reason=receiver(e,frames,hits)
        d=e["t"];old=states[d-1];now=states[d]if d<len(states)else report["end"]
        response=dict(**e,received=rec,attribution=reason,defense=defense(frames,e),
            lost_hp=old["hp"]-now["hp"],lost_shield=old["shield"]-now.get("shield",old["shield"]))
        for h in (6,9,22):response[str(h)]=early(frames,e,rec,h)
        damage.append(response)
    prediction={key:predictions(frames,h,key)for h,key in ((3,"p3"),(9,"p9"),(21,"p21"),(9,"legacy"),(9,"policy"),(9,"baseline"),(9,"residual"))}
    rates=event_counts(damage)
    for index,q in enumerate(frames):
        if not q["key"]&32 or q["held"]&32:continue
        follow=frames[index+1:index+8]
        within=next((i for i,x in enumerate(follow,1)if x["room"]==q["room"]and bits(x,"evading")),None)
        valid=index+1<len(frames)and frames[index+1]["held"]==q["key"]
        end=0
        if within is not None:
            for x in frames[index+within:]:
                if x["room"]!=q["room"]or not bits(x,"evading"):break
                end+=1
        incidents.append(dict(t=index,ready=bits(q,"ready"),read=valid,lag=within,span=end,heading=q["facing"],mask=q["key"],
           timed=bool(q["moving"]&2),other=bool(q["moving"]&4),model=q["sequence"]>0))
    effects_by_cause=Counter()
    for t,r in hits.items():
        for x in r:
            k="reading"if x["interior"]else"after_input"
            if x["amount"]>0:
                k+="_positive"
                if t<len(states)and t>0 and states[t]["taken"]>states[t-1]["taken"]:k+="_progress"
            else:k+="_zero"
            effects_by_cause[k]+=1
    return dict(source=digest(play/"threat-inputs.bin"),harm=digest(play/"hurt-receipts.tsv"),
        speed=measures,motion=motion_compare(frames),outcomes=rates,predictions=prediction,damage=damage,
        dash=dict(n=len(incidents),received=sum(r["read"]for r in incidents),confirmed=sum(r["lag"]is not None for r in incidents),examples=incidents),
        events=dict(effects_by_cause),scope="Recorded outcomes under the original active controller. No alternate execution inferred.")
