"""Audit fixed-horizon combat progress and interaction clocks from an isolated client."""
from __future__ import annotations

from collections import Counter, defaultdict
import math
import struct

from air_handover import read_table, digest, FULL
from switch_receipt import target_change

HORIZON = 120


def require(value, text):
    if not value:
        raise ValueError(text)


def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]


def amount(v):
    n = float(v)
    require(math.isfinite(n), "nonfinite amount")
    return n


def close(x, y):
    return math.isclose(x, y, rel_tol=1e-9, abs_tol=1e-6)


def flag(row, name):
    require(row[name] in ("1","0"), "boolean " + name)
    return row[name] == "1"


def clock_issue(r):
    tick,last,prior=map(int,(r["tick"],r["last"],r["previous"]))
    logic = tick-last < 15 or bool(prior & 2048)
    delta=f32(f32(amount(r["clock"]))-f32(amount(r["former"])))
    require(abs(f32(amount(r["delta"]))-delta) < 1.e-5, "interaction interval")
    wall=delta<f32(.209)
    require(flag(r,"logic")==logic and flag(r,"wall")==wall and
            flag(r,"fire")== (not logic and not wall), "use gate")
    return ("both" if wall else "logic") if logic else ("wall" if wall else "pass")


def check_impacts(events, stream):
    by=defaultdict(list)
    last=-1
    total=0.
    for i,event in enumerate(events):
        at,t=int(event["at"]),int(event["tick"])
        require(int(event["seq"])==i+1 and at>=last and -1<=t<len(stream), "event order")
        last=at
        if t>=0:
            r=stream[t]
            require(int(r["at"])<=at and (t+1==len(stream) or at<=int(stream[t+1]["at"])), "event clock")
            require(event["room"]==r["room"] and event["key"]==r["mask"] and event["actor"]==r["actor"],"event context")
        qty=amount(event["amount"])
        require(qty>0,"nonpositive damage")
        total+=qty
        require(close(amount(event["credited"]),total) and close(amount(event["sum"]),total),"cumulative credit")
        by[t].append((int(event["victim"]),qty))
    running=0.
    count=0
    for i,r in enumerate(stream):
        for _,qty in by[i-1]:
            running+=qty
            count+=1
        require(count==int(r["hitCount"]) and close(running,amount(r["total"])) and
                close(running,amount(r["sum"])), "credit at observation " + str(i))
    return by,total


def ranked(scores, r):
    if not scores:
        require(int(r["choice"])==int(r["choices"])==0,"absent ranks")
        return False
    require(len(scores)==int(r["choices"]) and
            all(z["last"]==r["original"] and z["room"]==r["room"] and z["tick"]==r["tick"] for z in scores),
            "candidate identity")
    ids=[z["actor"]for z in scores]
    require(len(set(ids))==len(ids), "ambiguous identities")
    best=min(scores,key=lambda k:amount(k["value"]))
    require(r["choice"]==best["actor"],"selection mismatch at "+r["tick"])
    return True


def inspect_switch(rows, scores, impacts, t, kind, horizon=HORIZON):
    a,r=rows[t-1],rows[t]
    old,new=int(a["actor"]),int(r["actor"])
    require(old!=new and old and new, "two opponents")
    candidates={int(s["actor"]):s for s in scores}
    eligible=old in candidates and new in candidates
    delta=None
    if eligible:
        delta=amount(candidates[old]["value"])-amount(candidates[new]["value"])
    first={"old":None,"new":None,"other":None}
    totals={"old":0.,"new":0.,"other":0.}
    reversed_at=next_actor=last=None
    n=0
    stop="horizon"
    for j in range(1,horizon+1):
        if t+j>=len(rows):
            stop="budget"
            break
        z=rows[t+j]
        if z["room"]!=r["room"] or z["version"]!=r["version"]:
            stop="scene"
            break
        if not flag(z,"valid") or int(z["sampled"])!=FULL or z["held"]!=rows[t+j-1]["mask"]:
            stop="unconfirmed"
            break
        last=z
        n=j
        for victim,points in impacts.get(t+j-1,()):
            label="new" if victim==new else "old" if victim==old else "other"
            totals[label]+=points
            if first[label] is None:
                first[label]=j
        if flag(z,"fought") and int(z["actor"])!=new:
            if next_actor is None:
                next_actor=j
            if reversed_at is None and int(z["actor"])==old:
                reversed_at=j
    before=reversed_at is not None and (first["new"] is None or reversed_at<first["new"])
    return dict(t=t,room=int(r["room"]),reason=kind,old=old,new=new,both_eligible=eligible,
                advantage=delta,choice=int(r["choice"]),choices=len(scores),new_wins=r["choice"]==r["actor"],
                first=first,credited=totals,through=n,stop=stop,next_focus=next_actor,back=reversed_at,
                back_before_hit=before,no_new=first["new"] is None and n==horizon,
                taken=amount(last["taken"])-amount(r["taken"]) if last else None,
                kills=int(last["kills"])-int(r["kills"]) if last else None)


def inspect_uses(stream, issued, hz):
    counts=Counter();steps=Counter()
    attempts=[];last_press=-1
    for t,r in enumerate(stream):
        requests=issued.get(t,[])
        require(len(requests)==int(r["requested"]) and int(r["requestTick"])==(t if requests else -1), "use count")
        conditions=[]
        for a in requests:
            require(int(a["at"])<=int(r["at"])and (t==0 or int(a["at"])>=int(stream[t-1]["at"])) and
                    a["previous"]==r["prior"],"use order")
            conditions.append(clock_issue(a))
        require(conditions.count("pass")==int(r["allowed"]), "press authorization")
        counts.update(conditions)
        now=int(r["mask"])
        rising=bool(now&2048 and not int(r["prior"])&2048)
        if conditions:
            status=conditions[0] if len(set(conditions))==1 else "mixed"
            steps[status]+=1
            if status=="pass" and not rising:
                steps["different_final"]+=1
        if not rising:
            continue
        x=stream[t+1] if t+1<len(stream) else None
        received=bool(x and int(x["sampled"])==FULL and int(x["held"])==now)
        contact=bool(received and x["room"]==r["room"])
        item=dict(t=t,room=int(r["room"]),focus=int(r["focus"]),name=r["name"],offer=r["offer"],
                  mode=r["mode"],price=int(r["price"]),why=r["reason"],pass_request="pass" in conditions,
                  clock_gap_ms=(int(r["at"])-int(stream[last_press]["at"]))*1000/hz if last_press>=0 else None,
                  step_gap=t-last_press if last_press>=0 else None,received=received,same_room=contact)
        if contact:
            item["delta"]={k:amount(x[k])-amount(r[k]) for k in ("gold","bones","hp","shield","quartz","objects","items")}
            item["focus_left"]=x["focus"]!=r["focus"]
        attempts.append(item)
        last_press=t
    return dict(calls=dict(counts),controls=dict(steps),rising=attempts)


def audit(folder):
    files=("actions.bin","outcomes.tsv","steering.tsv","impacts.tsv","focus-scores.tsv","use-requests.tsv")
    tape=[z[0] for z in struct.iter_unpack("<I",(folder/"actions.bin").read_bytes())]
    stream=list(read_table(folder/"outcomes.tsv"))
    require(len(stream)==len(tape)>0, "control coverage")
    hz=int(stream[0]["hz"])
    require(hz>0,"frequency")
    facts=defaultdict(list)
    for z in read_table(folder/"focus-scores.tsv"):
        t=int(z["tick"])
        require(0<=t<len(stream),"candidate bounds")
        facts[t].append(z)
    use=defaultdict(list)
    for z in read_table(folder/"use-requests.tsv"):
        t=int(z["tick"])
        require(0<=t<len(stream),"clock bounds")
        use[t].append(z)
    impacts,total=check_impacts(list(read_table(folder/"impacts.tsv")),stream)
    issues=[];unknown=0;matches=0;eligible=0;overridden=0
    travel={};previous=None
    for m in read_table(folder/"steering.tsv"):
        t=int(m["tick"]);r=stream[t]
        require(r["mask"]==m["mask"]and r["room"]==m["room"]and r["actor"]==m["battleActor"]
                and r["fought"]==m["fought"] and r["version"]==m["version"], "motion binding")
        if previous is not None:
            travel[t]=target_change(previous,m)
        previous=m
    switches=[]
    for t,r in enumerate(stream):
        require(t==int(r["tick"])and int(r["mask"])==tape[t]and int(r["hz"])==hz and
                (t==0 or int(r["at"])>=int(stream[t-1]["at"])),"tape order")
        require(int(r["prior"])==(tape[t-1] if t else 0),"previous control at "+str(t))
        ok=ranked(facts.get(t,[]),r)
        eligible+=int(ok)
        if flag(r,"fought") and ok and r["choice"]!=r["actor"]:
            overridden+=1
        if not t:continue
        if int(r["sampled"])==FULL:
            if int(r["held"])!=tape[t-1]:
                issues.append(t)
            else:matches+=1
        else:unknown+=1
        a=stream[t-1]
        if (a["room"]==r["room"] and a["version"]==r["version"] and flag(a,"valid") and flag(r,"valid") and
            flag(r,"fought") and flag(a,"fought") and a["actor"]!=r["actor"] and
            int(r["sampled"])==FULL and r["held"]==a["mask"]):
            switches.append(inspect_switch(stream,facts.get(t,[]),impacts,t,travel.get(t)))
    require(not issues,"held disagreement at "+str(issues[:10]))
    check=inspect_uses(stream,use,hz)
    return dict(controls=len(tape),hits=sum(map(len,impacts.values())),unassigned=len(impacts.get(-1,[])),
                damage=total,matches=matches,missing=unknown,eligible=eligible,overridden=overridden,
                switches=switches,interaction=check,relations=dict(Counter(x["reason"] or "not_paired" for x in switches)),
                files={k:digest(folder/k) for k in files})
