"""One-step roof contact timing with a strict barrier between predictors and observations."""
from __future__ import annotations
from collections import Counter, defaultdict
import hashlib
import csv
import math
import struct

from contact_runs import check

HEAD=struct.Struct("<ii")
DECK=struct.Struct("<fffi")
POSITION=struct.Struct("<i5fi??iii")
LINE=struct.Struct("<ffff")
ANSWER=struct.Struct("<iii4f???")
NAMES=("end","start","extent","entry","plane")


def scenes(path):
    ledger={}
    for filename,ground in (("graph.tsv",True),("geometry.tsv",False)):
        with (path/filename).open(encoding="utf-8-sig") as h:
            for q in csv.DictReader(h,delimiter="\t"):
                key=int(q["room"]),int(q["version"])
                value=ledger.setdefault(key,dict(start=int(q["tick"]),ground={},lines=[],origin=set()))
                check(value["start"]==int(q["tick"]),"geometry changed inside a version")
                value["origin"].add(filename)
                if ground:
                    if q["kind"]=="ground":
                        index=int(q["id"])
                        check(index not in value["ground"],"ambiguous support")
                        value["ground"][index]=DECK.pack(float(q["left"]),float(q["right"]),float(q["y"]),int(q["flags"]))
                elif q["shape"]=="segment":
                    a=tuple(float(q[k])for k in "abcd")
                    check(all(math.isfinite(x)for x in a),"invalid segment")
                    value["lines"].append(a)
    for item in ledger.values():
        rows=item["ground"]
        check(set(rows)==set(range(len(rows))),"sparse deck")
        payload=[struct.pack("<i",len(rows))]
        payload.extend(rows[i] for i in range(len(rows)))
        payload.append(struct.pack("<i",len(item["lines"])))
        payload.extend(LINE.pack(*q)for q in item["lines"])
        item["bytes"]=b"".join(payload)
        normalized=sorted(LINE.pack(*q)for q in item["lines"])
        item["layout"]=hashlib.sha256(b"".join(normalized)).hexdigest()
    return ledger


def allowed(v):
    return v["width"]>.04 and v["height"]>.2 and v["ready"] and not v["lock"]


def measurements(folder):
    loaded={}
    with (folder/"steering.tsv").open(encoding="utf-8-sig")as h:
        for r in csv.DictReader(h,delimiter="\t"):
            t=int(r["tick"])
            check(t not in loaded,"duplicate actor state")
            body=dict(t=t,room=int(r["room"]),version=int(r["version"]),x=float(r["x"]),y=float(r["y"]),
                width=float(r["width"]),height=float(r["height"]),vy=float(r["vy"]),dt=float(r["dt"]),
                facing=int(r["facing"]),ground=r["ground"]=="1",air=int(r["air"]),floor=int(r["from"]),
                evade=r["evade"]=="1",dash=r["dash"]=="1",ready=r["actorReady"]=="1",lock=r["inputLock"]=="1",
                masked=int(r["mask"]),ceiling=r["ceiling"]=="1",held=int(r["held"]),sampled=int(r["sampled"]),
                head=r["head"],activity=r["action"],guided=r["guided"]=="1")
            check(all(math.isfinite(body[k])for k in ("x","y","width","height","dt","vy")),"nonfinite body")
            loaded[t]=body
    return loaded


def single(v):
    """Only data visible as of the given issue, including the selected button mask."""
    return POSITION.pack(v["t"],v["x"],v["y"],v["vy"],v["width"],v["height"],v["floor"],v["ground"],
                         v["dash"],v["air"],v["facing"],v["masked"])


def eligibility(current, future, scene):
    if scene is None or len(scene["origin"])!=2 or not scene["lines"]:
        return "geometry_missing"
    if scene["start"]>current["t"]:
        return "late_geometry"
    if current["ground"] and current["floor"] not in scene["ground"]:
        return "ground_missing"
    if not (allowed(current) and allowed(future)):
        return "body"
    if future["sampled"]!=262143 or future["held"]!=current["masked"]:
        return "control"
    if any(current[k]!=future[k]for k in ("room","version","head","width","height")):
        return "boundary"
    if current["ceiling"]:
        return "existing_contact"
    return "ok"


def layers(start):
    normal=abs(start["dt"]-1/60)<=1e-4
    physical=(start["masked"] & ~19)==0 and not start["evade"]
    return dict(primary=normal and physical,motion=physical,normal=normal,
        simple=not start["activity"] and physical and normal, guided=start["guided"])


def prepare(history, records, geometry):
    packets=defaultdict(list)
    lookup={}
    rejected=Counter()
    for span in history:
        eligible=span["group"]=="different" and span["stop"]=="land"
        start=span["t"]
        for t in range(start,start+span["through"]):
            first=records[t];last=records[t+1]
            key=first["room"],first["version"]
            entry=geometry.get(key)
            why=eligibility(first,last,entry)
            if why!="ok":
                rejected[(eligible,why)]+=1
                continue
            check(t not in lookup,"duplicate boundary")
            packets[key].append(single(first))
            lookup[t]=dict(origin=start,episode=eligible,group=span["group"],censored=span["stop"]!="land",
                           head=first["head"],layout=entry["layout"],label=last["ceiling"],point=t,
                           actual_x=last["x"],actual_y=last["y"],start_x=first["x"],start_y=first["y"],
                           vx_held=bool(first["masked"]&3),jump=bool(first["masked"]&16),action=first["activity"],
                           **layers(first))
    raw=[HEAD.pack(276830,len(packets))]
    for k,data in packets.items():
        raw += [geometry[k]["bytes"],struct.pack("<i",len(data)),*data]
    check(len(lookup)+sum(rejected.values())==sum(v["through"] for v in history), "cohort conservation")
    return b"".join(raw),lookup,{k:sum(v for (e,why),v in rejected.items() if k==why)for k in set(x[1] for x in rejected)},{
        why:v for (e,why),v in rejected.items() if e}


def read_result(raw, reference):
    check(len(raw)==len(reference)*ANSWER.size, "wrong prediction count")
    data={}
    for t,flags,supports,x,y,vy,adjusted,end,launch,wall in ANSWER.iter_unpack(raw):
        check(t in reference and t not in data and 0<=flags<32 and bool(flags&1)==end,"simulation result")
        check(all(math.isfinite(a)for a in (x,y,vy,adjusted)), "invalid coordinates")
        data[t]=dict(reference[t],prediction=flags,caps=supports,estimated_x=x,
                     free_y=y,estimated_y=adjusted,launched=launch,wall=wall,free_vy=vy)
    return [data[k]for k in sorted(data)]


def temporal(predictions, truth):
    # Sorted interval matching, one unit of capacity per actual or proposed contact.
    i=j=n=0
    while i<len(predictions) and j<len(truth):
        if predictions[i]<truth[j]-1:
            i+=1
        elif truth[j]<predictions[i]-1:
            j+=1
        else:
            i+=1;j+=1;n+=1
    return n


def compare(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[(r["sample"],r["origin"])].append(r)
    for group in groups.values():
        steps=[r["point"] for r in group]
        check(sorted(set(steps))==steps,"trajectory order")
    estimates={}
    for i,name in enumerate(NAMES):
        tp=fp=fn=fixed=lost=covered=any_truth=any_tp=any_fp=0
        for segment in groups.values():
            yes=[];pred=[]
            for r in segment:
                t=r["point"]
                known=bool(r["label"]);value=bool(r["prediction"]&(1<<i))
                reference=bool(r["prediction"]&1)
                if known:yes.append(t)
                if value:pred.append(t)
                tp+=int(known and value);fp+=int(value and not known);fn+=int(known and not value)
                fixed+=int(reference!=known and value==known)
                lost+=int(reference==known and value!=known)
            covered+=temporal(pred,yes)
            any_truth+=int(bool(yes))
            any_tp+=int(bool(yes and pred))
            any_fp+=int(bool(pred and not yes))
        estimates[name]=dict(tp=tp,fp=fp,fn=fn,better=fixed,worse=lost,near=covered,
              flight_positive=any_truth,flight_tp=any_tp,flight_fp=any_fp,
              precision=tp/(tp+fp) if tp+fp else None,recall=tp/(tp+fn) if tp+fn else None)
    check(all(v["tp"]+v["fn"]==estimates["end"]["tp"]+estimates["end"]["fn"] for v in estimates.values()),
          "same true population")
    return dict(n=len(rows),flights=len(groups),reports=sum(x["label"] for x in rows),models=estimates)


def report(rows):
    main=[r for r in rows if r["episode"] and r["primary"]]
    ordinary=[r for r in main if r["simple"]]
    def cut(key):
        return {k:compare([r for r in main if r[key]==k])for k in sorted({r[key]for r in main})}
    return dict(all_observed=compare(rows),finished=compare([r for r in rows if r["episode"]]),
          off_clock=compare([r for r in rows if r["episode"] and not r["normal"]]),
          action_or_dash=compare([r for r in rows if r["episode"] and not r["motion"]]),
          primary=compare(main),ordinary=compare(ordinary),guided=compare([r for r in main if r["guided"]]),
          by_head=cut("head"),by_layout=cut("layout"),by_episode=cut("sample"),
          clean=compare([r for r in main if r["clean"]]),resource_ok=compare([r for r in main if r["approved"]]))
