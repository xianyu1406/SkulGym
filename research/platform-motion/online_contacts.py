"""Online contact estimates scored at the decision boundary, never using the pending label."""
from __future__ import annotations

from collections import Counter,deque,defaultdict
from statistics import fmean
from air_handover import read_table,digest,FULL
from contact_horizon import data,check

STEP=22
EDGE=64
OPTIONS=("flat","trial","pooled","form","contact","conditions")


def rate(rows):
    return (sum(v["label"]for v in rows)+1)/(len(rows)+2)


def predict(form,all_forms,context):
    # All rows are already settled. Recent feedback is a local estimate.
    p=rate(form)
    def conditional(group):
        return (sum(r["label"]for r in group)+4*p)/(len(group)+4)
    n=len(form);landed=sum(r["label"]for r in form)
    return dict(flat=.5,trial=landed/(1+n),pooled=rate(all_forms),form=p,
        contact=conditional([x for x in form if x["context"][2]==context[2]]),
        conditions=conditional([x for x in form if x["context"]==context]))


def eligible(record,previous):
    key=record["mask"]
    return bool(record["valid"]and record["fought"]and record["actor"]and record["sampled"]==FULL and key&EDGE and
                not key&~(EDGE|3)and not previous&EDGE)


def mark(t,states,events,pose):
    source=states[t];role=pose.get(t)
    if not role:return "missing_head",None
    first=None;victims=set();target=False
    for j in range(t,t+STEP):
        if j+1>=len(states):return "end",None
        n=states[j+1]
        if n["room"]!=source["room"]:return "room",None
        if not n["valid"]or n["sampled"]!=FULL:return "unknown",None
        if j==t and n["held"]!=source["mask"]:return "readback",None
        if not pose.get(j+1):return "missing_head",None
        if pose[j+1]!=role:return "form_changed",None
        batch={unit for unit,value in events.get(j,())if value>0 and unit}
        target|=source["actor"] in batch
        if batch and first is None:
            first=j;victims=batch
    if len(victims)>1:return "ambiguous",None
    return "complete",dict(label=int(source["actor"]in victims),target=int(target),first=first,
                           victim=next(iter(victims))if victims else None)


def history_at(t,states,events,context):
    a=states[t];unit=a["actor"];r=a["room"]
    recent=any(u==unit and amount>0 for i in range(max(0,t-STEP),t)if states[i]["room"]==r
               for u,amount in events.get(i,()))
    return [context[t],int(a["choices"]>1),int(recent),int(a["ground"])]


def measure(states,events,pose,context):
    heads=defaultdict(lambda:deque(maxlen=32));pool=deque(maxlen=32)
    pending=0;last=None;result=[];counts=Counter()
    for t,a in enumerate(states):
        if not eligible(a,states[t-1]["mask"]if t else 0):continue
        if t<pending:counts["overlap"]+=1;continue
        pending=t+STEP
        if t not in context:counts["actor_unbound"]+=1;continue
        if t not in pose:counts["missing_head"]+=1;continue
        form=pose[t];tail=heads[form]
        check(not pool or pool[-1]["end"]<=t,"pending data")
        observed=history_at(t,states,events,context)
        quote=predict(tail,pool,observed)
        status,reward=mark(t,states,events,pose)
        counts[status]+=1
        if status!="complete":continue
        pair=(a["room"],a["actor"])
        q=dict(t=t,end=t+STEP,room=a["room"],actor=a["actor"],form=form,
            context=observed,trials=len(tail),landed=sum(x["label"]for x in tail),
            repeat=None if last is None else last==pair,forecast=quote,**reward)
        last=pair;result.append(q)
        tail.append(q);pool.append(q)
    return dict(candidates=sum(counts.values()),counts=dict(counts),opportunities=result)


def episode(play):
    states,hits=data(play)
    pose={int(a["tick"]):a["head"]for a in read_table(play/"steering.tsv") if a["actorReady"]=="1"and a["sampled"]==str(FULL)}
    context={}
    for z in read_table(play/"focus-scores.tsv"):
        t=int(z["tick"])
        if int(z["actor"])!=states[t]["actor"]or not states[t]["mask"]&EDGE:continue
        check(t not in context and int(z["room"])==states[t]["room"],"ranked actor")
        context[t]=int(int(z["from"])>=0 and z["from"]==z["to"])
    result=measure(states,hits,pose,context)
    result["files"]={k:digest(play/k)for k in ("outcomes.tsv","actions.bin","impacts.tsv","steering.tsv","focus-scores.tsv")}
    return result


def performance(rows):
    if not rows:return dict(n=0)
    p={model:fmean((a["forecast"][model]-a["label"])**2 for a in rows)for model in OPTIONS}
    return dict(n=len(rows),landed=sum(a["label"]for a in rows),any_hit=sum(a["target"]for a in rows),
                absent=sum(a["victim"] is None for a in rows),brier=p,
                mean={m:fmean(x["forecast"][m]for x in rows)for m in OPTIONS})


def summary(rows):
    return dict(all=performance(rows),new=performance([a for a in rows if a["trials"]==0]),
        seen=performance([a for a in rows if a["trials"]>0]),
        repeated=performance([a for a in rows if a["repeat"] is True]),
        different=performance([a for a in rows if a["repeat"] is False]),
        prior_contact=performance([a for a in rows if a["context"][2]]),
        no_contact=performance([a for a in rows if not a["context"][2]]))
