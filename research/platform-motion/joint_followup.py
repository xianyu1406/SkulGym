"""Observed outcomes following a logged choice. Unexecuted trajectories have no outcome."""
from __future__ import annotations
from collections import Counter,defaultdict
from math import hypot
from contact_horizon import data,check
from air_handover import read_table,digest,FULL
from joint_evidence import final_choice,distribution

MOVE=1|2|8|16|32
ATTACK=64|128|256
DASH=32


def positions(rows):
    good={}
    for q in rows:
        t=int(q["tick"])
        check(t not in good,"duplicate pose")
        if q["room"]!=q["stateRoom"]or q["sampled"]!=str(FULL)or q["actorReady"]!="1":continue
        good[t]=dict(x=float(q["x"]),y=float(q["y"]),height=float(q["height"]),width=float(q["width"]),
            room=int(q["stateRoom"]),floor=int(q["from"]),ceiling=int(q["ceiling"]),wall=int(q["left"])or int(q["right"]),
            ground=int(q["ground"]),head=q["head"])
    return good


def trajectory(pose,room,t,end):
    """Count only observed adjacent changes. Unobserved gaps are not zero movement."""
    known=[(j,pose[j]) for j in range(t,end+1)if j in pose and pose[j]["room"]==room]
    missing=end-t+1-len(known)
    if not known:return dict(missing=missing,complete=False)
    left=ceiling=wall=flips=0
    previous=None;direction=0;start=pose.get(t);finish=pose.get(end)
    path=0.;speed_changes=0
    for j,item in known:
        if previous is not None and previous[0]+1==j:
            a=previous[1]
            ceiling+=int(bool(item["ceiling"]and not a["ceiling"]))
            wall+=int(bool(item["wall"] and not a["wall"]))
            dx=item["x"]-a["x"];dy=item["y"]-a["y"]
            path+=hypot(dx,dy)
            h=1 if dx>.015 else -1 if dx<-.015 else 0
            if h:
                speed_changes+=1
                flips+=int(direction*h<0)
                direction=h
            if start and a["ground"]and not item["ground"]:left+=1
        else:direction=0
        previous=(j,item)
    ready=start is not None and finish is not None and start["room"]==finish["room"]==room
    net=hypot(finish["x"]-start["x"],finish["y"]-start["y"])if ready else None
    same_floor=bool(ready and start["ground"]and finish["ground"]and start["floor"]>=0 and start["floor"]==finish["floor"])
    return dict(missing=missing,complete=missing==0,net=net,path=path,directions=speed_changes,
        reversals=flips,ceiling_starts=ceiling,wall_starts=wall,takeoffs=left,same_floor=same_floor,
        returned=bool(same_floor and left>0 and missing==0),width=start["width"]if ready else None)


def follow(states,impacts,pose,t,horizon,ids,actors):
    base=states[t];last=t;stop="complete";first=first_any=next_target=None;victims=[]
    attack=dash=0;damage=0.;hit_by=None;contact={};turns=0;dir0=0
    for j in range(t,t+horizon):
        if j+1>=len(states):stop="end";break
        current=states[j];seen=states[j+1]
        if seen["room"]!=base["room"]:stop="transition";break
        if not seen["valid"]or seen["sampled"]!=FULL or current["mask"]!=seen["held"]:
            stop="unconfirmed";break
        age=j+1-t;last=j+1
        damage_events=[(id_,v) for id_,v in impacts.get(j,()) if v>0]
        if damage_events and first_any is None:first_any=age
        who=sorted(set(k for k,_ in damage_events if k in ids))
        if who and first is None:first=age;victims=who
        for actor in who:contact.setdefault(actor,age)
        damage+=sum(v for _,v in damage_events)
        if hit_by is None and seen["taken"]>base["taken"]:hit_by=age
        if next_target is None and seen["fought"] and seen["actor"]!=base["actor"]:next_target=age
        attack+=int(bool(current["mask"]&ATTACK))
        dash+=int(bool(current["mask"]&DASH))
        direct=current["mask"]&3
        if direct in (1,2):
            turns+=int(dir0!=0 and dir0!=direct);dir0=direct
    age=last-t;incoming=states[last]["taken"]-base["taken"]
    shape=trajectory(pose,base["room"],t,last)
    # A diagnostic, not proof of a stuck character. A stationary useful attack
    # is deliberately kept separate from stationary non-damaging movement.
    quiet=bool(stop=="complete" and shape["complete"] and shape["net"]<=shape["width"]and damage==0)
    return dict(age=age,status=stop,first=first,first_any=first_any,victims=victims,incoming=incoming,
       first_harm=hit_by,output=damage,attack_controls=attack,dash_controls=dash,turns=turns,
       other_focus=next_target,first_by={kind:contact.get(who)for kind,who in actors.items()},
       movement=shape,no_motion_no_damage=quiet,dead=states[last]["hp"]<=0)


def choose(rows,interval,predicate=lambda q:True):
    stop=-1
    for item in rows:
        if item["t"]<stop or not predicate(item):continue
        yield item
        stop=item["t"]+interval


def summarize(rows,h):
    found=[q[h]for q in rows]
    done=[r for r in found if r["status"]=="complete"]
    poses=[r for r in done if r["movement"]["complete"]]
    unique=[q for q in rows if len(q[h]["victims"])==1]
    summary=dict(n=len(found),status=dict(Counter(v["status"]for v in found)),unique_first=len(unique),
        face=dict(Counter(v["role"]for v in rows)),first_action=dict(Counter(v["first_key"]for v in rows)),
        changed_before_hit=sum(r["other_focus"]is not None and (r["first"]is None or r["other_focus"]<r["first"])for r in done),
        first_hit=distribution([r["first"]for r in done if r["first"]is not None]),
        first_any=distribution([r["first_any"]for r in done if r["first_any"]is not None]),
        incoming=distribution([r["incoming"]for r in done]),output=distribution([r["output"]for r in done]),
        elapsed=sum(r["age"]for r in done),attempted=sum(r["attack_controls"]for r in done),
        dodged=sum(r["dash_controls"]for r in done),hurt=sum(r["first_harm"]is not None for r in done),
        motion_complete=len(poses),returns=sum(r["movement"]["returned"]for r in poses),
        reversals=sum(r["movement"]["reversals"]for r in poses),rapid_reversals=sum(r["movement"]["reversals"]>=3 for r in poses),
        unproductive_proximity=sum(r["no_motion_no_damage"]for r in poses),repeated_ceiling=sum(r["movement"]["ceiling_starts"]>=2 for r in poses))
    for name in ("incumbent","proposal","offense","distance","neutral","no_history"):
        summary[name]=dict(correct=sum(r["actors"][name]==r[h]["victims"][0] for r in unique),
            first_time=distribution([r["first_by"][name] for r in done if r["first_by"][name]is not None]),
            observed=sum(r["first_by"][name]is not None for r in done))
    return summary
def labels(candidates,s):
    by={int(u["id"])for u in candidates}
    base=int(s["chosen"])
    check(base in by and len(candidates)==len(by),"actor set")
    def value(u):
        return float(u["gapX"])+2.35*float(u["gapY"])+7*int(u["hidden"])
    near=int(min(candidates,key=lambda u:(value(u),int(int(u["id"])!=base)))["id"])
    names=dict(incumbent=base,proposal=int(s["selected"]),offense=int(s["attackId"]),
               distance=near,neutral=int(s["noPriorId"]),no_history=int(s["noHistoryId"]))
    check(set(names.values())<=by,"unknown alternatives")
    return names


def collect(play,rebuilt,units):
    states,hits=data(play)
    poses=positions(read_table(play/"steering.tsv"))
    candidates=defaultdict(list)
    for v in read_table(units):candidates[int(v["tick"])].append(v)
    recipes=list(read_table(rebuilt))
    check(set(candidates)=={int(s["tick"])for s in recipes} and len(recipes)==len(candidates),"set of ticks")
    rows=[];counts=Counter()
    for s in recipes:
        t=int(s["tick"]);a=states[t]
        if s["valid"]!="1":counts["invalid"]+=1;continue
        q=candidates[t]
        if any(s[k]=="0"for k in ("noPriorId","noHistoryId")):counts["unavailable"]+=1;continue
        actors=labels(q,s)
        if not a["fought"]or a["actor"]!=actors["incumbent"]:counts["not_engaged"]+=1;continue
        if not t or a["held"]!=states[t-1]["mask"]or a["sampled"]!=FULL:counts["unconfirmed"]+=1;continue
        chosen=final_choice(s)
        proposal=int(s[chosen+"Mask"]);reference=int(s["incMask"])
        key=a["mask"]
        overlap=key&MOVE
        match=("both"if overlap==proposal==reference else "proposed"if overlap==proposal else "incumbent"if overlap==reference else "neither")
        survivor=int(s["jointMask"])!=int(s["safeMask"])
        lower=any(q0["deck"]!=s["floor"]and int(q0["deck"])>=0 and int(s["floor"])>=0 for q0 in q)
        change=actors["incumbent"]!=actors["proposal"]
        row=dict(t=t,room=a["room"],version=a["version"],form=s["form"],count=len(q),actors=actors,key=key,
            role="different" if change else "same",different_input=proposal!=reference,first_key=match,original=reference,recommended=proposal,
            safety_option=survivor,mixed_deck=lower,hazards=int(s["danger"]),covered_by_shield=float(s["shield"])>0,
            experience=int(s["trials"]),contacts=int(s["landed"]),stable=int(s["stable"]),offered=int(s[chosen+"Window"]),
            forecast_risk=float(s[chosen+"Risk"]),inc_risk=float(s["incRisk"]),first_forecast=int(s[chosen+"First"]))
        ids={int(v["id"])for v in q}
        for h in (22,120):row[str(h)]=follow(states,hits,poses,t,h,ids,actors)
        rows.append(row)
    counts["engaged"]=len(rows)
    check(sum(counts.values())==len(recipes),"reasons")
    cuts={}
    for selector,predicate in (("engaged",lambda r:True),("contest",lambda r:r["count"]>1),
                ("different",lambda r:r["role"]=="different"),("changed_input",lambda r:r["different_input"]),
                ("threat",lambda r:r["hazards"]>0),("multi_deck",lambda r:r["mixed_deck"])):
        cuts[selector]={}
        for span in (22,120):
            seq=list(choose(rows,span,predicate))
            cuts[selector][str(span)]=summarize(seq,str(span))
    return dict(recorded=dict(counts),slices=cuts,events=rows,bindings={p.name:digest(p)for p in
        (play/"steering.tsv",play/"actions.bin",play/"outcomes.tsv",play/"impacts.tsv",rebuilt,units)},
        scope="Observations only. Slices overlap each other. Windows within each slice start at the earliest eligible tick without overlap.")
