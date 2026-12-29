"""The forecast for the ACTUAL actor is the reference for movement adherence."""
from __future__ import annotations
from collections import Counter
from joint_binary import motion
from local_choice import MOVE,FULL,provenance
from joint_evidence import table,digest

H=(1,3,6,12,22)


def check(condition,reason):
    if not condition:raise ValueError(reason)


def command(mask):
    if mask&32:return "dash"
    if mask&16:return "drop"if mask&8 else "jump"
    if mask&3:return "horizontal"
    if mask&8:return "down"
    return "stationary"


def path_for_actor(event,reference,reduced):
    # Never compare a command proposed for a different foe to the original
    # fighter and call it an actuator override.
    a=event["actor"]
    if not event["realized"]or a!=event["intent"]:return None,"not_executed"
    if event["assignment"]==0:
        check(a==int(reference["incId"])==event["base"],"raw actor")
        mask=int(reference["incMask"]);path=int(reference["incPath"])
        if mask!=event["prior_forecast"]:return None,"numeric"
    else:
        check(a==int(reduced["limitedActor"])==event["proposal"],"changed actor")
        mask=int(reduced["limitedMask"]);path=int(reduced["limitedPath"])
        check(mask==event["forecast"],"forecast")
    check(mask==motion(path,0),"path onset")
    return path,"bound"


def follow(event,path,states,pose,stage):
    t=event["t"];base=states[t]
    report=provenance(stage,motion(path,0))
    facts=dict(t=t,arm=event["assignment"],path=path,actor=event["actor"],type=command(motion(path,0)),
       forecast=motion(path,0),final=int(base["mask"]),threats=event["threats"],form=event["form"],source=report)
    stopped="complete";prefix=age=0;other=state_change=None;matches=[]
    for i in range(22):
        j=t+i
        if j+1>=len(states):stopped="end";break
        a=states[j];b=states[j+1]
        if a["room"]!=base["room"]or a["version"]!=base["version"]:stopped="scene";break
        if j not in pose:stopped="missing_pose";break
        m=pose[j]
        if m["head"]!=event["form"]:stopped="form";break
        if m["actorReady"]!="1"or m["inputLock"]!="0":stopped="not_ready";break
        if a["fought"]!="1"or int(a["actor"])!=event["actor"]:stopped="focus";break
        if int(b["sampled"])!=FULL or b["held"]!=a["mask"]:stopped="input";break
        if int(a["mask"])&~MOVE and other is None:other=i
        if m["action"]!=pose[t]["action"] and state_change is None:state_change=i
        ok=int(a["mask"])&MOVE==motion(path,i)
        if ok and i==prefix:prefix+=1
        matches.append(int(ok));age=i+1
    facts.update(age=age,reason=stopped,chain=prefix,other=other,action_change=state_change,matches=matches,
        navigation_matches_fight=bool(stage["navCount"]and (stage["nav"]&MOVE)==(stage["fight"]&MOVE)))
    return facts


def summarize(rows):
    checks={}
    for k in H:
        sampled=[d for d in rows if d["age"]>=k]
        pure=[d for d in sampled if d["other"]is None or d["other"]>=k]
        checks[str(k)]=dict(n=len(sampled),same=sum(d["chain"]>=k for d in sampled),
                            pure=len(pure),pure_match=sum(d["chain"]>=k for d in pure),
                            action_static=sum(d["action_change"]is None or d["action_change"]>=k for d in sampled))
    miss=[q for q in rows if q["age"]>=1 and q["chain"]==0]
    return dict(n=len(rows),follow=checks,censor=dict(Counter(d["reason"]for d in rows)),
       initial=dict(Counter(d["source"]["stage"]for d in rows)),
       initial_path=dict(Counter(d["type"]for d in rows)),different_path=dict(Counter(d["type"]for d in miss)),
       diff_nav=sum(d["source"]["calls"]>0 for d in miss),nav_equals_fight=sum(d["navigation_matches_fight"]for d in miss),
       nav_equals_projection=sum(d["source"]["navigation_agrees"]for d in miss),
       any_nav=sum(d["source"]["calls"]>0 for d in rows),unexpected_direction=sum(
           (x["forecast"]&3) in (1,2)and (x["final"]&3)in (1,2)and (x["forecast"]&3)!=(x["final"]&3)for x in miss),
       no_danger=sum(not q["threats"]for q in miss),other_key=sum(d["other"]==0 for d in miss),
       all_late=dict(Counter(k for r in rows for k in r["source"]["motion_changes"])))


def episode(play,trials,reconstructed,limited):
    marks={r["t"] for r in trials}
    reference={int(r["tick"]):r for r in table(reconstructed) if int(r["tick"])in marks}
    reduced={int(r["tick"]):r for r in table(limited) if int(r["tick"])in marks}
    state=list(table(play/"outcomes.tsv"))
    stage={int(r["tick"]):{k:int(v)for k,v in r.items()}for r in table(play/"key-stages.tsv")if int(r["tick"])in marks}
    keep={j for t in marks for j in range(t,t+22)}
    pose={int(r["tick"]):r for r in table(play/"steering.tsv")if int(r["tick"])in keep}
    records=[];counts=Counter()
    check(len(marks)==len(trials)and marks==set(reference)==set(reduced)==set(stage),"occurrences")
    for e in trials:
        t=e["t"]
        p,reason=path_for_actor(e,reference[t],reduced[t]);counts[reason]+=1
        if p is not None:
            record=follow(e,p,state,pose,stage[t])
            check(record["final"]==stage[t]["issued"]==e["entry_mask"],"actual keys")
            records.append(record)
    return dict(conditions=dict(counts),examples=records,summary=summarize(records),
       files={p.name:digest(p)for p in (reconstructed,limited,play/"outcomes.tsv",play/"key-stages.tsv",play/"steering.tsv")})
