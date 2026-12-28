"""Trace interaction clocks and target delivery without defining a purchase by a key."""
from __future__ import annotations
from collections import Counter,defaultdict
import re
import math

from air_handover import digest,read_table

PHASES=("begin","export","quit","cleaned","shutdown")
CLOCKS={"interact1","interact2","press1","press2","release1"}
SOURCES=("press","release","interact","update")
PATTERN=re.compile(r"\[SkulGym study boundary\] (begin|export|quit|cleaned|shutdown) (-?\d+) (\d+)")


def check(condition,label):
    if not condition:
        raise ValueError(label)


def log_stages(lines,marks,alerts):
    signals=[]
    for i,v in enumerate(lines,1):
        m=PATTERN.search(v)
        if m:
            stage,t,f=m.groups()
            signals.append(dict(line=i,stage=stage,t=int(t),frame=int(f)))
    check([(v["stage"],v["t"],v["frame"])for v in signals]==marks,"native log markers")
    anomalies=[]
    for item in alerts:
        prev=[x for x in signals if x["line"]<item["line"]]
        following=[x for x in signals if x["line"]>item["line"]]
        anomalies.append(dict(line=item["line"],method=item["method"],
              prior=prev[-1]["stage"]if prev else None,after=following[0]["stage"]if following else None))
    return dict(markers=signals,anomalies=anomalies)


def sequence(table,states,n):
    check(n==len(table),"events count")
    last=unity=tick=-1
    wall=-1.
    marks=[];clock=[];receipts=[];stack=[]
    counts=Counter()
    for i,row in enumerate(table):
        code=row["code"]
        at,t,u,p,who,key,room=map(int,(row[k]for k in ("at","tick","unity","focus","target","key","room")))
        check(i==int(row["seq"])and at>=last and t>=tick and -1<=t<len(states)and u>=unity,"order")
        if t>=0:
            r=states[t]
            check(int(r["tick"])==t and int(r["mask"])==key and int(r["focus"])==p and int(r["room"])==room,"command binding")
        effective=bool(t>=0 and len(marks)==1)
        if code in PHASES:
            check(not stack,"call straddles marker")
            marks.append((code,t,u))
        elif code in CLOCKS:
            now=float(row["seconds"])
            check(math.isfinite(now)and now>=wall and who==0,"native clock")
            counts[code]+=1
            clock.append(dict(site=code,t=t,unity=u,current=now,active=effective,focus=p))
            wall=now
        elif code.endswith("-in")and code[:-3]in SOURCES:
            check(who!=0,"missing receiver")
            stack.append(dict(method=code[:-3],t=t,unity=u,room=room,focus=p,object=who,
                           active=effective,button=key,start=at,sequence=i))
        elif code.endswith("-out")and code[:-4]in SOURCES:
            check(stack,"orphan return")
            v=stack.pop()
            check((t,u,who,code[:-4])==(v["t"],v["unity"],v["object"],v["method"]),"unpaired call")
            v.update(end=at,through=i)
            receipts.append(v)
        else:
            raise ValueError("unknown site: "+code)
        tick=t;unity=u;last=at
    check(not stack,"incomplete call")
    check([z[0]for z in marks]==list(PHASES) and marks[0][1]==-1 and
          all(m[1]==len(states)-1 for m in marks[1:]),"order of lifecycle observations")
    return marks,clock,sorted(receipts,key=lambda q:q["sequence"])


def assign(receipts,presses,states,limit=60):
    check(limit>0,"window")
    indexes=[p["t"] for p in presses]
    check(indexes==sorted(set(indexes)) and all(0<=i<len(states) for i in indexes),"press order")
    ticks=defaultdict(list)
    for k,a in enumerate(receipts):
        if a["active"]:ticks[a["t"]].append(k)
    claimed=set()
    out=[]
    for j,press in enumerate(presses):
        t=press["t"]
        check(int(states[t]["mask"])&2048 and int(states[t]["focus"])==press["focus"],"unbound interaction")
        high=min(t+limit,len(states),indexes[j+1] if j+1<len(indexes)else len(states))
        stop=next((i for i in range(t+1,high) if int(states[i]["room"])!=press["room"]),high)
        refs=[v for i in range(t,stop)for v in ticks[i]]
        check(not claimed.intersection(refs),"cross-attribution")
        claimed.update(refs)
        same=[k for k in refs if receipts[k]["object"]==press["focus"]]
        if not press["received"]:
            status="missed_readback"
        elif not press["focus"]:
            status="no_focus"
        elif same:
            status="called"
        elif refs:
            status="different"
        else:
            status="not_observed"
        out.append(dict(t=t,room=press["room"],object=press["focus"],kind=press["name"].split("/")[0],
                        button=press["pass_request"],confirmed=press["received"],
                        horizon=stop-t,calls=refs,matched=same,status=status,
                        delay=receipts[same[0]]["t"]-t if same else None))
    unknown=[i for i,r in enumerate(receipts) if r["active"] and i not in claimed]
    return out,unknown


def inspect(folder,outcome,log):
    controls=list(read_table(folder/"outcomes.tsv"))
    check(len(controls)==outcome["controls"] and all(digest(folder/k)==h for k,h in outcome["files"].items()),"audited controls")
    hz,final,clocks,calls,n=map(int,(folder/"hand.count").read_text(encoding="utf-8-sig").split())
    check(hz>0 and final==len(controls)-1 and clocks==5 and calls==4,"hook sites")
    marks,clock,actions=sequence(list(read_table(folder/"hand-events.tsv")),controls,n)
    file,=(folder/"logs").glob("player-*.log")
    check(digest(file)==log["file"] and log["total"]==len(log["records"]),"log agreement")
    headings=log_stages(file.read_text("utf8",errors="replace").splitlines(),marks,log["records"])
    keys,unused=assign(actions,outcome["interaction"]["rising"],controls)
    return dict(hz=hz,heading=headings,sites=[clocks,calls],timeline=clock,
                activity=dict(Counter(r["site"] for r in clock if r["active"])),
                objects=actions,links=keys,unassigned=unused,coverage=dict(Counter(z["status"]for z in keys)),
                calls=dict(Counter(x["method"]for x in actions if x["active"])),
                files={k:digest(folder/k) for k in ("hand-events.tsv","hand.count")},
                scope="A completed virtual call is evidence of receipt, not a claim of a purchase or reward.")
