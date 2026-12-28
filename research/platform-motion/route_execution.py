"""Check a movement plan from its initial proposal to the first physically visible landing."""
from __future__ import annotations

import collections
import statistics
import struct
from air_handover import read_table, digest, FULL, usable
from terrain_split import fingerprint

MOVE = 1|2|8|16|32
LIMIT = 150


def proposed(r):
    return (r["requested"]=="1" and r["guided"]=="1" and int(r["age"])==0
            and int(r["predictedTicks"])>0 and min(int(r["source"]),int(r["target"]))>=0)


def leg(by,t,limit=LIMIT):
    a=by[t]
    if not proposed(a) or limit<1:
        raise ValueError("not a proposal")
    source=int(a["source"]);target=int(a["target"])
    forecast=int(a["predictedTicks"])
    result=dict(t=t,room=int(a["room"]),version=int(a["version"]),form=a["head"],
                op=int(a["movement"]),source=source,target=target,goal=int(a["to"]),
                horizon=forecast,button=int(a["mask"]),request=int(a["proposedMask"]),strict=False)
    if not usable(a) or a["ground"]!="1" or int(a["from"])!=source or source==target:
        return dict(**result,status="unbound")
    anomalies={}
    first=None
    depart=None
    touch=None
    current=a
    age=0
    reason="horizon"
    ceiling=[]
    revisions=[]
    previous_prediction=forecast
    def once(name,i):
        if name not in anomalies:
            anomalies[name]=i
    for i in range(limit):
        now=by.get(t+i+1)
        if now is None:
            reason="gap"
            break
        if a["room"]!=now["room"] or a["version"]!=now["version"]:
            reason="scene"
            break
        if not usable(now) or int(now["sampled"])!=FULL or current["mask"]!=now["held"]:
            reason="unverified"
            break
        age=i+1
        valid=(current["source"]==a["source"] and current["target"]==a["target"]
               and int(current["age"])==i and current["guided"]=="1")
        if not valid:
            once("lost_guidance",i)
        if not valid and proposed(current):
            once("replacement",i)
        if current["requested"]!="1":
            once("no_request",i)
        elif current["to"]!=a["to"]:
            once("other_destination",i)
        if int(current["proposedMask"])<0:
            once("missing_proposal",i)
        elif current["proposedMask"]!=current["mask"]:
            once("different_input",i)
        if int(current["mask"]) & ~MOVE:
            once("other_key",i)
        if int(current["mask"]) & 512:
            once("swap_key",i)
        if now["head"]!=current["head"]:
            once("form_change",age)
        if now["ceiling"]=="1":
            ceiling.append(age)
        if valid and int(current["predictedTicks"])>0 and int(current["predictedTicks"])!=previous_prediction:
            previous_prediction=int(current["predictedTicks"])
            revisions.append([i,previous_prediction])
        if float(now["damageTaken"])>float(a["damageTaken"]):
            once("hurt",age)
        floor=int(now["from"]) if now["ground"]=="1" else -1
        current=now
        if now["ground"]=="1" and floor<0:
            reason="no_floor"
            break
        if depart is None and (floor<0 or floor!=source):
            depart=age
        if floor>=0 and depart is not None:
            touch=floor
            reason="hit" if floor==target else "returned" if floor==source else "other"
            break
    if reason=="horizon" and depart is None:reason="no_departure"
    changes={"lost_guidance","missing_proposal","different_input","form_change","no_request"}
    if age:
        first=min((j for k,j in anomalies.items() if k in changes),default=None)
    complete=touch is not None
    delay=age-forecast if reason=="hit" else None
    result.update(status=reason,age=age,touch=touch,depart=depart,
       strict=bool(complete and first is None),checkpoint=first,interruptions=anomalies,
       ceiling=ceiling,same_form=("form_change" not in anomalies),revisions=revisions,delay=delay,
       hurt=float(current["damageTaken"])-float(a["damageTaken"]),
       kills=int(current["kills"])-int(a["kills"]),x=float(a["x"]),y=float(a["y"]),
       end_x=float(current["x"]),end_y=float(current["y"]))
    return result


def analyze(folder):
    tape=[v[0] for v in struct.iter_unpack("<I",(folder/"actions.bin").read_bytes())]
    n=len(tape);geometry=collections.defaultdict(list)
    for z in read_table(folder/"graph.tsv"):
        if z["kind"]!="ground":continue
        geometry[int(z["room"]),int(z["version"])].append((float(z["left"]),float(z["right"]),float(z["y"]),int(z["flags"])))
    keys={k:fingerprint(rows,2)for k,rows in geometry.items()}
    by={};last=-1;future=-1;times=[];guided=0
    for r in read_table(folder/"steering.tsv"):
        i=int(r["tick"])
        if not last<i<n or int(r["mask"])!=tape[i]:raise ValueError("tape mismatch")
        last=i
        if r["guided"]=="1" and int(r["age"])==0:guided+=1
        if proposed(r):
            future=i+LIMIT
            times.append(i)
        if i<=future:by[i]=r
    rows=[]
    for i in times:
        x=leg(by,i)
        x["terrain"]=keys.get((x["room"],x["version"]))
        rows.append(x)
    return dict(controls=n,age_zero=guided,proposals=rows,files={k:digest(folder/k)for k in ("actions.bin","steering.tsv","graph.tsv")})


def summaries(rows):
    start=[z for z in rows if z["status"]!="unbound"]
    contacts=[z for z in start if z["touch"] is not None]
    continuous=[z for z in contacts if z["strict"]]
    def marks(q):
        delays=[v["delay"]for v in q if v["delay"] is not None]
        return dict(n=len(q),by_end=dict(collections.Counter(v["status"]for v in q)),
           correct=len(delays),zero=sum(d==0 for d in delays),within_two=sum(abs(d)<=2 for d in delays),
           mean_signed=statistics.fmean(delays) if delays else None,
           mae=statistics.fmean(abs(d) for d in delays) if delays else None,
           p95=sorted(map(abs,delays))[(95*len(delays)-1)//100]if delays else None,
           ceiling=sum(bool(v["ceiling"])for v in q),revised=sum(bool(v["revisions"])for v in q))
    events=collections.Counter(key for r in start for key in r["interruptions"])
    before=collections.Counter(k for r in start for k,age in r["interruptions"].items()
                               if r["depart"] is None or age<r["depart"])
    return dict(n=len(rows),bound=marks(start),landed=marks(contacts),consistent=marks(continuous),
       operations={str(i):dict(all=marks([v for v in start if v["op"]==i]),
                         strict=marks([v for v in continuous if v["op"]==i]))
                   for i in sorted(set(v["op"]for v in start))},
       interruptions=dict(events),before_depart=dict(before),
       complete_same_head=marks([v for v in contacts if v["same_form"]]),
       interrupted_on_contact=marks([v for v in contacts if not v["strict"]]))
