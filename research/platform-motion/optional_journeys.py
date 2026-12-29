"""Read only historical offer states. Physical gain and resource pickup remain separate labels."""
from collections import Counter, defaultdict
import bisect
import gzip
import json
import math
import struct

import numpy as np

from observed_progress import need,runs,reversals

ROW=struct.Struct("<ifB")
TARGET=struct.Struct("<i5fi")
CHECK=struct.Struct("<ii5fB")
CONDITIONS={"reference":(.75,1.,5/60), "costly":(.35,.75,2.25/60), "cheap":(1.5,2.45,10.5/60)}
USE=2048


def f32(v):
    return struct.unpack("<f",struct.pack("<f",v))[0]


def distance(x,y,a,b):
    return math.hypot(x-a,y-b)


def objects(q):
    ids=q["objectIds"] or []
    names=q["objectNames"] or []
    data=q["objects"] or []
    sell=q["stock"] or []
    prices=q["prices"] or []
    need(len(data)==len(ids)*6 and len(ids)==len(names)==len(sell)==len(prices),"object count")
    targets=[];exits=[]
    for i,uid in enumerate(ids):
        loc=data[6*i:6*i+6]
        x,y=f32(q["x"]+loc[0]),f32(q["y"]+loc[1])
        active=bool(loc[2] and loc[3])
        if loc[5]:
            exits.append((x,y,active))
        parts=(sell[i] or "").split("|")
        if ((names[i] or "").split("/")[0] in ("Potion","DroppedPotion","PurchasablePotion") and
              active and prices[i]==0 and len(parts)==2 and parts[0]=="Heal" and parts[1].isdigit() and int(parts[1])>0):
            targets.append(dict(id=uid,x=x,y=y,health=int(parts[1]),visible=bool(loc[4])))
    return targets,exits


def offer(r, t, q, expected_map):
    if q is None or q["frame"]>t or t-q["frame"]>60:
        return None,"no_current_state"
    if q["room"]!=r["room"] or q["map"]!=expected_map:
        return None,"different_room"
    if not r["clear"] or r["enemies"] or not r["live"]:
        return None,"combat_or_locked"
    targets,doors=objects(q)
    selected=[v for v in targets if v["id"]==r["focus"]]
    if not selected:
        if r["focus"]:
            return None,"another_focus"
        selected=targets
    if len(selected)!=1:
        return None,"ambiguous" if len(selected)>1 else "no_measured_free_item"
    x=selected[0]
    if not x["id"] or not doors:
        return None,"no_alternative"
    reward=min(x["health"],max(0,r["max_hp"]-r["hp"]))
    if not reward:
        return None,"no_deficit"
    active=bool(r["focus"]==x["id"] if r["focus"] else x["visible"])
    return dict(t=t,age=t-q["frame"],room=r["room"],id=x["id"],gain=reward,face=active,x=r["x"],y=r["y"],
                gx=x["x"],gy=x["y"],posted=x["health"],taken=r["taken"],walking=r["walking"],
                doors=[(a,b) for a,b,_ in doors],open=any(z[2] for z in doors)), "eligible"


def price_each(offers, rates, condition):
    width,reach,speed=CONDITIONS[condition]
    history={}
    room=None
    for q in offers:
        t,who,x,y,gx,gy=q["t"],q["id"],q["x"],q["y"],q["gx"],q["gy"]
        if room!=q["room"]:
            history={};room=q["room"]
        dist=distance(x,y,gx,gy)
        extra=min(max(0,dist+distance(gx,gy,a,b)-distance(x,y,a,b)-2*reach) for a,b in q["doors"])
        cost=distress=0.
        h=history.get(who)
        same=bool(h and distance(gx,gy,h["gx"],h["gy"])<=width)
        if not q["face"]:
            cost=rates[t]*extra/speed
            if same:
                unpaid=max(0,min(h["best"],dist)-width)
                distress=max(0,h["loss"]-h["largest"])*unpaid/(width+h["earned"])
        q[condition]=dict(detour=extra,delay=extra/speed,distance=dist,rate=float(rates[t]),opportunity=float(cost),
              blocked=distress,time=bool(cost>q["gain"]),route=bool(distress>q["gain"]),
              defer=bool(max(cost,distress)>q["gain"]))
        if not q["walking"]:
            continue
        if not same:
            history[who]=dict(gx=gx,gy=gy,best=dist,loss=0.,earned=0.,largest=0.,time=t,taken=q["taken"])
            continue
        if t==h["time"]+1:
            gain=max(0,h["best"]-dist)
            harm=max(0,q["taken"]-h["taken"])
            w=math.exp(-gain/max(.1,width))
            h["loss"]=h["loss"]*w+harm
            h["earned"]=h["earned"]*w+gain
            h["largest"]=max(w*h["largest"],harm)
        h.update(best=min(h["best"],dist),time=t,taken=q["taken"])


def corroborate(path, n, offers):
    raw=path.read_bytes()
    need(raw[:8]==b"SGPATH02" and struct.unpack_from("<i",raw,8)==(n,) and
         struct.unpack_from("<ii",raw,len(raw)-8)==(-1,len(offers)) and len(raw)==20+CHECK.size*len(offers),"C# rows")
    largest=defaultdict(float)
    data=CHECK.iter_unpack(raw[12:-8])
    for current,q in zip(data,offers,strict=True):
        tick,who,*val,answer=current
        ref=q["reference"]
        need(tick==q["t"] and q["id"]==who and answer==ref["defer"], "decision parity")
        for k,x in zip(("rate","distance","detour","opportunity","blocked"),val,strict=True):
            need(math.isclose(ref[k],x,rel_tol=2.e-4,abs_tol=2.e-4), "C# pricing drift "+k)
            largest[k]=max(largest[k],abs(ref[k]-x))
    return dict(count=len(offers),numerical=dict(largest))


def write_packet(path,a,live,quotes):
    n=len(live)
    b=bytearray(struct.pack("<8si",b"SGPATH01",n))
    for i,(room,amount,mark) in enumerate(zip(a["room"],a["taken"],live,strict=True)):
        q=quotes.get(i)
        visible=int(mark)
        if q is not None:
            visible|=2+4*int(q["face"])+8*int(q["walking"])
        b.extend(ROW.pack(int(room),amount,visible))
        if q:
            b.extend(TARGET.pack(q["id"],q["x"],q["y"],q["gx"],q["gy"],q["gain"],len(q["doors"])))
            for pair in q["doors"]:
                b.extend(struct.pack("<ff",*pair))
    if path.exists():
        need(path.read_bytes()==b,"changed inputs")
    else:
        with path.open("xb")as f:
            f.write(b)


def approach(why):
    return why.startswith("potion ") or why in ("potion","descend potion")


def adjacent(a,b):
    return a[0]==b[0] and a[1]==b[1]


def grouped(active,rooms,maps):
    for i,j in runs(active):
        first=i
        for k in range(i+1,j):
            if not adjacent((rooms[k-1],maps[k-1]),(rooms[k],maps[k])):
                yield first,k
                first=k
        yield first,j


def receipt(t,a,states,index,uid):
    n=len(a["hp"])
    cap=min(t+120,n-1)
    has_focus=bool(uid and a["interacting"][t]==uid)
    reason="horizon" if cap==t+120 else "end"
    raised=None
    actual=t
    for j in range(t+1,cap+1):
        if a["room"][j]!=a["room"][t] or a["map"][j]!=a["map"][t]:
            reason="scene";break
        if a["hp"][j]>a["hp"][j-1] and raised is None:
            raised=j
        actual=j
        if int(a["pressed"][j]) & USE:
            reason="another_use"
            break
    snapshots=index[bisect.bisect_right(index,t):bisect.bisect_right(index,actual)]
    gone=bool(uid and any(uid not in (states[q]["objectIds"]or []) for q in snapshots))
    return dict(t=t,read=has_focus,increase=raised,gone=gone,samples=len(snapshots),end=actual,why=reason,
        restorative=bool(has_focus and raised is not None),strong=bool(has_focus and raised is not None and gone))


def payments(path, a, words):
    counted=Counter()
    records=[]
    with path.open("rb")as f:
        for item in f:
            tx=json.loads(item)
            if tx["chosen"] not in ("act potion","plan potion"):
                continue
            t=tx["frame"]
            need(0<=t<len(a["gold"]),"receipt index")
            fields={"room":a["room"][t], "gold":a["gold"][t],"bones":a["bones"][t],
                    "hp":a["hp"][t],"maxHp":a["maxHp"][t],"shield":a["shield"][t],
                    "skull":words[int(a["skull"][t])],"map":words[int(a["map"][t])]}
            bad=[k for k,v in fields.items() if (tx[k]!=v if isinstance(v,str)
                   else not math.isclose(tx[k],float(v),abs_tol=.001,rel_tol=1.e-6))]
            counted[tx["chosen"]]+=1
            counted["quantity_mismatch"]+=int(bool(bad))
            rows=[q for q in tx["bids"] if q["action"]=="potion"]
            records.append(dict(t=t,chosen=tx["chosen"],offer_count=len(rows),issues=bad,
                   read=int(a["held"][t]),options=[{k:r[k]for k in ("id","price","offer","value","marginal","travel")}for r in rows]))
    return dict(counts=dict(counted),rows=records)


def analyze(folder, data, codes, sample):
    a=data["fields"]
    n=len(a["held"])
    need(n==240000 and np.all(a["held"]==a["requested"]), "original controls")
    words={v:k for k,v in codes.items()}
    lookup=__import__("prefix_context").decode(folder/"actor.labels")
    kinds=np.array([int(approach(lookup[k]))+2*int(lookup[k] in ("use potion","field use potion"))
                    for k in np.unique(a["why"])],dtype=np.int8)
    keys=np.unique(a["why"])
    roles=np.zeros(int(max(keys))+1,dtype=np.int8);roles[keys.astype(int)]=kinds
    marks=roles[a["why"].astype(np.int32)]
    spans=list(grouped(marks>0,a["room"],a["map"]))
    active=(a["hp"]>0)&(a["blocked"]==0)&(a["dialogue"]==0)
    known=active[:-1]&active[1:]&(a["room"][:-1]==a["room"][1:])&(np.diff(a["taken"])>=0)
    steps=np.r_[0,np.cumsum(known)]
    amount=np.r_[0,np.cumsum(np.where(known,np.diff(a["taken"]),0))]
    rates=np.divide(amount,steps,out=np.zeros(n),where=steps>0)
    detail=payments(folder/"decisions.jsonl",a,words)
    mask=np.zeros(n,dtype=bool)
    for l,r in spans:
        mask[max(0,l-60):min(n,r+121)]=True
    states={}
    with gzip.open(folder/"states.jsonl.gz","rb") as f:
        for raw in f:
            row=json.loads(raw)
            i=row["frame"]
            if not 0<=i<n or not mask[i]:
                continue
            need(i not in states and row["room"]==a["room"][i] and row["map"]==words[int(a["map"][i])],
                 "state timing")
            need(all(math.isclose(row[k],a[k][i],rel_tol=1.e-6,abs_tol=.0001)for k in ("x","y","hp","taken")),
                 "object frame")
            states[i]=row
    sparse=sorted(states)
    options=[];reasons=Counter();uncertain=Counter()
    shift={}
    for l,r in spans:
        for i in range(l,r):
            j=bisect.bisect_right(sparse,i)-1
            current=None if j<0 else states[sparse[j]]
            focus=int(a["interacting"][i])
            v=dict(room=int(a["room"][i]),focus=focus,clear=bool(a["cleared"][i]),enemies=int(a["enemyCount"][i]),
                    live=bool(active[i]),hp=float(a["hp"][i]),max_hp=float(a["maxHp"][i]),walking=bool(marks[i]==1),
                    taken=float(a["taken"][i]),x=float(a["footX"][i]),y=float(a["footY"][i]))
            q,why=offer(v,i,current,words[int(a["map"][i])])
            reasons[why]+=1
            if q is not None:
                options.append(q)
                if q["age"]:
                    uncertain["prior_sample"]+=1
            if int(a["pressed"][i])&USE:
                uid=focus if focus else 0
                record=receipt(i,a,states,sparse,uid)
                record["priced"]=bool(q and q["id"]==uid)
                record["observed_usable"]=bool(current is not None and current["frame"]==i and uid in (current["objectIds"]or []))
                shift[i]=record
    for condition in CONDITIONS:
        price_each(options,rates,condition)
    by_time={q["t"]:q for q in options}
    need(len(by_time)==len(options),"ambiguous timestamps")
    write_packet(sample,a,active,by_time)
    cases=[]
    for l,r in spans:
        stop=min(r,n-1)
        items=[by_time[i]for i in range(l,r)if i in by_time]
        results=[shift[k]for k in range(l,r)if k in shift]
        calls=[int(a["interacting"][i])for i in range(l,r)if a["interacting"][i]]
        goals=sorted({q["id"]for q in items})
        declared=[q for q in detail["rows"]if l<=q["t"]<r]
        applied={q["t"]for q in declared if q["chosen"]=="act potion"}
        response=[v for v in results if v["priced"] and v["observed_usable"] and v["t"] in applied]
        purchase=any(v["restorative"] for v in response)
        validated=any(v["strong"] for v in response)
        relevant=bool(len(goals)==1 and all(not v["issues"]for v in declared) and
             not any(q["id"]!=goals[0] for v in declared if v["offer_count"]==1 for q in v["options"]))
        increase=np.maximum(0,np.diff(a["taken"][l:stop+1]))
        x=a["footX"][l:stop+1];y=a["footY"][l:stop+1]
        q0=items[0] if items else None
        seen=dict(time=lambda v:v["reference"]["time"],route=lambda v:v["reference"]["route"],
          either=lambda v:v["reference"]["defer"],all_three=lambda v:all(v[k]["defer"]for k in CONDITIONS),
          exact=lambda v:v["age"]==0 and v["reference"]["defer"],
          exact_all=lambda v:v["age"]==0 and all(v[k]["defer"]for k in CONDITIONS))
        verdicts={}
        for name,predicate in seen.items():
            hit=next((q for q in items if predicate(q)),None)
            if hit is not None:
                t=hit["t"]
                verdicts[name]=dict(t=t,seen=hit["age"],remaining=stop-t,injury=float(np.maximum(0,np.diff(a["taken"][t:stop+1])).sum()),
                  gained=float(a["hp"][stop]-a["hp"][t]),delta=hit["reference"]["detour"],benefit=hit["gain"],
                  time=hit["reference"]["opportunity"],route=hit["reference"]["blocked"],age=t-l,
                  later_benefit=any(v["t"]>=t and v["strong"]for v in response))
        transport=math.fsum(np.hypot(np.diff(x),np.diff(y)))
        full=dict(start=l,end=r,active=r-l,closed=stop<n-1,room=int(a["room"][l]),map=words[int(a["map"][l])],
              hp=float(a["hp"][l]),hp_end=float(a["hp"][stop]),shield=float(a["shield"][l]),net=float(a["hp"][stop]-a["hp"][l]),
              added=float(increase.sum()),hits=int(np.count_nonzero(increase>0)),traces=[l0["t"]for l0 in items],
              distance=transport,net_dist=distance(x[0],y[0],x[-1],y[-1]),reverse_x=reversals(x),reverse_y=reversals(y),
              candidates=len(items),first=q0,latest=items[-1]["t"]if items else None,ids=goals,unambiguous=relevant,
              observations=sum(1 for v in items if v["age"]==0),applied=sorted(applied),accepted=results,
              any_use=bool(results),focus=bool(calls),recovered=purchase,object_left=validated,
              associated=bool(any(v["strong"] for v in results)),effective_releases=len(response),
              without_use_loss=bool(not results and increase.sum()>0),loss_exceeds_first=bool(q0 and increase.sum()>q0["gain"]),
              no_visible_activation=bool(q0 and not q0["open"]),rejected=verdicts)
        cases.append(full)
    return dict(samples=detail,coverage=dict(reasons),roles=int(np.count_nonzero(marks)),earlier=dict(uncertain),
                cases=cases,quotes=options,clock=n,usable=int(steps[-1]),cumulative=float(amount[-1]))


def report(cases):
    sides=("time","route","either","all_three","exact","exact_all")
    summary=dict(n=len(cases),ticks=sum(x["active"]for x in cases),proposals=sum(x["candidates"]for x in cases),
                 priced=sum(bool(x["candidates"])for x in cases),known=sum(x["unambiguous"]for x in cases),
                 ever_used=sum(x["any_use"]for x in cases),linked=sum(x["recovered"]for x in cases),
                 verified=sum(x["object_left"]for x in cases),associated=sum(x["associated"]for x in cases),
                 loss_without_use=sum(x["without_use_loss"]for x in cases),
                 total_harm=math.fsum(x["added"]for x in cases),
                 absorbed=math.fsum(x["added"]for x in cases if x["without_use_loss"]))
    for name in sides:
        selected=[x for x in cases if name in x["rejected"]]
        summary[name]=dict(stopped=len(selected),nonambiguous=sum(x["unambiguous"]for x in selected),
            decline_later_gained=sum(x["rejected"][name]["later_benefit"]for x in selected),
            decline_later_used=sum(any(r["t"]>=x["rejected"][name]["t"] for r in x["accepted"])for x in selected),
            negative=sum(x["without_use_loss"]for x in selected),
            later_loss=math.fsum(x["rejected"][name]["injury"] for x in selected),
            remaining=sum(x["rejected"][name]["remaining"]for x in selected))
    return summary
