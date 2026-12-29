"""Count changes at observed boundaries, not once per step of a lasting condition."""
from __future__ import annotations
from collections import Counter
import csv
import math
import struct


def check(test, message):
    if not test:
        raise ValueError(message)


def read_segment(folder):
    commands=[q[0] for q in struct.iter_unpack("<I",(folder/"actions.bin").read_bytes())]
    history={}
    required=("tick room version held mask sampled from to head actorReady inputLock "
              "ground ceiling requested dt x y vx vy goalX goalY damageTaken").split()
    with (folder/"steering.tsv").open(encoding="utf-8-sig") as h:
        rows=csv.DictReader(h,delimiter="\t")
        check(set(required).issubset(rows.fieldnames),"motion observations")
        for q in rows:
            t=int(q["tick"])
            check(0<=t<len(commands) and int(q["mask"])==commands[t] and t not in history,
                  "control binding")
            v={name:int(q[name]) for name in ("tick","room","version","held","mask","sampled","from","to")}
            for name in ("actorReady","inputLock","ground","ceiling","requested"):
                check(q[name] in ("0","1"), "unknown signal")
                v[name]=q[name]=="1"
            for name in ("dt","x","y","vx","vy","goalX","goalY","damageTaken"):
                if name in ("goalX","goalY") and not v["requested"] and not q[name]:
                    v[name]=None
                    continue
                v[name]=float(q[name])
                check(math.isfinite(v[name]),"position or time error")
            v["head"]=q["head"]
            v["actor"]=int(q["battleActor"]) if q.get("battleActor") else 0
            history[t]=v
    check(list(history)==sorted(history),"non-monotonic observations")
    return history,commands


def boundary(a,b):
    if a is None or b is None or b["tick"]!=a["tick"]+1:
        return "missing"
    for key in ("room","version","head"):
        if a[key]!=b[key]:
            return key
    if not b["actorReady"] or b["inputLock"]:
        return "cannot_act"
    if b["sampled"]!=262143 or a["mask"]!=b["held"]:
        return "input"
    return None


def goal(v):
    return v["to"] if v["requested"] and v["to"]>=0 else None


def changes(actions):
    """Switches between two valid requests only. No filling across interruptions."""
    steps=[]
    for j,(a,b) in enumerate(zip(actions,actions[1:]),1):
        u,v=goal(a),goal(b)
        if u is None or v is None or boundary(a,b):
            continue
        known=bool(a["actor"] and b["actor"])
        other=(a["actor"]!=b["actor"]) if known else None
        if u==v and not other:
            continue
        label=("new_actor" if u==v else "unknown" if other is None else "both" if other else "same_actor")
        phase="on_support" if b["ground"] else "away"
        steps.append(dict(t=b["tick"],source=u,goal=v,other=other,label=label,phase=phase))
    return steps


def contacts(rows):
    """Closed-left readout at t=0 is used only as the previous signal."""
    check(rows,"initial signal")
    runs=[]
    active=None
    for j in range(1,len(rows)):
        a,b=rows[j-1:j+1]
        check(boundary(a,b) is None,"contact across a gap")
        if b["ceiling"]:
            if active is None:
                active=dict(t=b["tick"],last=b["tick"],rise=not a["ceiling"],length=0,dt=0.,
                    demand=goal(a),actor=a["actor"],before_x=a["x"],before_y=a["y"],
                    vy=a["vy"],key=a["mask"],airborne=not b["ground"])
                runs.append(active)
            active["last"]=b["tick"]
            active["length"]+=1
            active["dt"]+=b["dt"]
        else:
            active=None
    for k,r in enumerate(runs):
        r["trailing"]=r["last"]==rows[-1]["tick"]
        r["clear_before"]=r["t"]-runs[k-1]["last"]-1 if k else None
    return runs


def describe(rows, target, src):
    initial=rows[0]["tick"]
    contact=contacts(rows)
    shifts=changes(rows[:-1])
    by_goal=[z for z in shifts if z["source"]!=z["goal"]]
    idx=next((i for i in range(1,len(rows))
              if not rows[i]["ground"] or rows[i]["from"]!=src),None)
    visits=[]
    for i in range(idx if idx is not None else len(rows),len(rows)):
        last,now=rows[i-1:i+1]
        if now["ground"] and now["from"]>=0 and (not last["ground"] or last["from"]!=now["from"]):
            visits.append(dict(t=now["tick"],support=now["from"],demand=goal(last)))
    elapsed=rows[-1]["tick"]-initial
    return dict(t=initial,through=elapsed,source=src,original=target,shift=shifts,
                goal_steps=sum(s["requested"] and s["to"]!=target for s in rows[:-1]),
                inactive=sum(not s["requested"] for s in rows[:-1]),
                switched=len(by_goal),first_switch=by_goal[0]["t"] if by_goal else None,
                observed_goals=sum(goal(v)is not None for v in rows[:-1]),
                first_exit=None if idx is None else initial+idx,touches=visits,contact=contact,
                reports=sum(r["length"] for r in contact),rises=sum(r["rise"] for r in contact),
                again3=sum(1 for r in contact if (r["clear_before"] or 0)>=3),
                again6=sum(1 for r in contact if (r["clear_before"] or 0)>=6),
                original_at=next((r["t"] for r in visits if r["support"]==target),None),
                current_at=next((r["t"] for r in visits if r["support"]==r["demand"]),None),
                back=next((r["t"] for r in visits if r["support"]==src),None),
                damage=rows[-1]["damageTaken"]-rows[0]["damageTaken"])


def exact(history, item):
    t=item["tick"]
    rows=[history[j] for j in range(t,t+item["through"]+1)]
    result=describe(rows,item["goal"],item["source"])
    check(result["reports"]==item["roof"] and result["inactive"]==item["no_request"] and
          result["goal_steps"]==item["later_goal_changes"], "legacy counts")
    check([[a["t"]-t,a["support"]] for a in result["touches"]]==item["via"], "legacy visits")
    check(result["original_at"]==(t+item["goal_at"] if item["goal_at"] is not None else None),
          "original target")
    return dict(result,old_stop=item["why_stop"],legacy_target=bool(item["goal_at"] is not None),
                earlier_choice=item["chosen"],scored=item["proposal"])


def flights(history, n):
    """Non-overlapping departure intervals with a readable source and later action."""
    skip=Counter()
    spans=[]
    for t in range(n-1):
        a,b=history.get(t),history.get(t+1)
        failure=boundary(a,b)
        if failure:
            skip[failure]+=1
            continue
        if not a["actorReady"] or a["inputLock"]:
            skip["earlier_lock"]+=1
            continue
        if not a["ground"] or b["ground"]:
            skip["no_departure"]+=1
            continue
        if a["from"]<0:
            skip["unknown_support"]+=1
            continue
        origin=a["from"]
        target=goal(a)
        label=("no_request" if not a["requested"] else "unknown" if target is None
               else "same" if target==origin else "different")
        values=[a,b]
        cursor=t+1
        stop=None
        while cursor<n-1:
            current=history.get(cursor+1)
            stop=boundary(values[-1],current)
            if stop:
                break
            values.append(current);cursor+=1
            if current["ground"]:
                stop="land" if current["from"]>=0 else "unknown_ground"
                break
        if not stop:
            stop="end"
        result=describe(values,target,origin)
        check(len(result["touches"])==int(stop=="land"),"one arrival per departure")
        touched=result["touches"][0] if result["touches"] else None
        if spans:
            check(spans[-1]["t"]+spans[-1]["through"]<=t,"overlapping departures")
        spans.append(dict(result,room=a["room"],version=a["version"],form=a["head"],group=label,stop=stop,
               landing=touched["support"] if touched else None,actor=a["actor"],dx=values[-1]["x"]-a["x"],
               dy=values[-1]["y"]-a["y"],first_goal=[a["goalX"],a["goalY"]],command=a["mask"]))
    check(len(spans)+sum(skip.values())==n-1,"all boundaries classified")
    return dict(edges=n-1,ignored=dict(skip),spans=spans)


def summary(rows):
    def count(test):
        return sum(1 for row in rows if test(row))
    return dict(n=len(rows),boundaries=dict(Counter(s["stop"] for s in rows if "stop" in s)),
        elapsed=sum(s["through"]for s in rows),reports=sum(s["reports"]for s in rows),
        runs=sum(len(s["contact"])for s in rows),rises=sum(s["rises"]for s in rows),
        continuous=count(lambda s:s["reports"]>0),twice=count(lambda s:s["rises"]>=2),
        twice3=count(lambda s:s["rises"]>=2 and s["again3"]),
        twice6=count(lambda s:s["rises"]>=2 and s["again6"]),
        prolonged=count(lambda s:s["reports"]>=2),raw_other=sum(s["goal_steps"] for s in rows),
        changes=sum(s["switched"]for s in rows),changed=count(lambda s:s["switched"]),
        different=count(lambda s:s["goal_steps"]),two_changes=count(lambda s:s["switched"]>1),
        actor_changes=dict(Counter(e["label"] for s in rows for e in s["shift"])),
        on_ground=sum(e["phase"]=="on_support" for s in rows for e in s["shift"] if e["source"]!=e["goal"]),
        observed_landings=count(lambda s:s["touches"]),recovered=count(lambda s:s["current_at"] is not None),
        original=count(lambda s:s["original_at"] is not None),back=count(lambda s:s["back"]is not None),
        hurt=math.fsum(v["damage"] for v in rows))


def breakdown(samples):
    episodes=[r for x in samples for r in x["examples"]]
    spans=[r for x in samples for r in x["movement"]["spans"]]
    main=[s for s in spans if s["group"]=="different"]
    known=[s for s in main if s["stop"]=="land"]
    def view(v):
        return dict(total=summary(v),changes=summary([s for s in v if s["switched"]]),
             constant=summary([s for s in v if not s["switched"] and s["observed_goals"]==s["through"]]),
             interrupted=summary([s for s in v if not s["switched"] and s["observed_goals"]<s["through"]]),
             ceiling=summary([s for s in v if s["contact"]]))
    skips=Counter()
    for x in samples:
        skips.update(x["movement"]["ignored"])
    return dict(processes=len(samples),excluded=dict(skips),all=summary(spans),
        groups={g:summary([s for s in spans if s["group"]==g]) for g in ("same","unknown","no_request","different")},
        windows=view(episodes),primary=view(main),complete=view(known),
        censored=view([s for s in main if s["stop"]!="land"]))
