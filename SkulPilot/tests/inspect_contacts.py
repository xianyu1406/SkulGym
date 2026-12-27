"""Audit real movement traces. Every frame number refers to the actual input tape.

A requested edge, a pressed button, a departure and a physical touchdown
are separate observations. Missing evidence is retained as a censoring event.
"""
from __future__ import annotations
import argparse
from collections import Counter, defaultdict
import csv, gzip, hashlib, json, math, struct, statistics
from itertools import groupby
from pathlib import Path

def sha(path):
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def load(path):
    with path.open(encoding="utf-8-sig") as f:
        rows=csv.reader(f,delimiter="\t")
        header=next(rows,None)
        if not header:raise ValueError("missing header")
        # Two early diagnostic builds re-used 'left' for both wall contact
        # and acknowledged departure. Bind that exact layout by position.
        if (header[10:12]==["left","right"] and header[-6:]==
            ["deferred","left","still","unconfirmed","retryCount","cancelLaunch"]):
            header[-5]="didDepart"
        if len(set(header))!=len(header):raise ValueError("ambiguous column")
        for raw in rows:
            if len(raw)!=len(header):raise ValueError("broken telemetry")
            x=dict(zip(header,raw))
            for k,v in x.items():
                if k in {"action","head","why","stateMap","kind","shape"}:continue
                if not v:x[k]=None
                else:x[k]=float(v) if "." in v or "e" in v.lower() else int(v)
                if x[k] is not None and not math.isfinite(x[k]):raise ValueError("nonfinite field")
            yield x

def key_at(tape,t):
    if t<0 or 4*t>=len(tape):raise ValueError("tape boundary")
    return struct.unpack_from("<I",tape,4*t)[0]

def compatible(a,b):
    return (a["room"],a["head"],a["version"])==(b["room"],b["head"],b["version"])

def contact(rows,i):
    start=rows[i];last=start
    s=dict(tick=start["tick"],room=start["room"],version=start["version"],source=start["source"],
           target=start["target"],op=start["movement"],form=start["head"],direction=start["facing"],
           actual_button=start["mask"],selected=start["roll"],predicted=start["nominal"],age=0,
           observed=None,ceiling=False,switched=False,other_input=False,guided=start.get("guided",0),
           x=start["x"],y=start["y"],launch=start["launch"],aim=start["land"],
           horizon=start.get("depth",0),planned=start.get("predictedTicks",-1))
    off=False
    for j in range(i+1,min(len(rows),i+142)):
        z=rows[j]
        if z["tick"]!=last["tick"]+1:s["end"]="gap";return s
        if not compatible(start,z):s["end"]="transition";return s
        s["age"]=z["tick"]-start["tick"]
        if z["sampled"]!=262143 or z["held"]!=last["mask"]:s["end"]="unconfirmed";return s
        s["other_input"] |= bool(last["mask"]&~(1|2|8|16|32))
        s["ceiling"] |= bool(z["ceiling"])
        if z["requested"] and start["requested"]:
            s["switched"]|=(z["to"]!=start["to"] or abs(z["goalX"]-start["goalX"])>.35 or abs(z["goalY"]-start["goalY"])>.35)
        if z["inputLock"] or not z["actorReady"]:s["end"]="locked";return s
        if not z["ground"]:off=True
        if z["ground"] and (off or z["from"]!=s["source"] and z["from"]>=0):
            s.update(observed=z["from"],landX=z["x"],landY=z["y"],airborne=off)
            s["end"]=("unknown_support" if z["from"]<0 else "hit" if z["from"]==s["target"]
                      else "returned" if z["from"]==s["source"] else "intermediate")
            return s
        if z["age"]==0 and z["movement"]>=0 and z["requested"]:
            s["end"]="replaced";return s
        last=z
    s["end"]="window" if off else "no_departure"
    return s

def targets(rows):
    # Segment by requested goal coordinates, not map/room or enemy names.
    a=[]
    for z in rows:
        if not z["requested"] or z["inputLock"]:
            if a:yield a
            a=[];continue
        if a and (not compatible(a[0],z) or z["tick"]!=a[-1]["tick"]+1 or
                  abs(z["goalX"]-a[0]["goalX"])>.35 or abs(z["goalY"]-a[0]["goalY"])>.35):
            yield a;a=[]
        a.append(z)
    if a:yield a

def measure(seq):
    a=seq[0];b=seq[-1];gx=a["goalX"];gy=a["goalY"]
    def distance(z):return math.hypot(z["x"]-gx,z["y"]-gy)
    turns=0;last=0
    for z in seq:
        d=z["mask"]&3
        if d in {1,2}:
            if last and d!=last:turns+=1
            last=d
    length=sum(math.hypot(z["x"]-u["x"],z["y"]-u["y"])for u,z in zip(seq,seq[1:]))
    return dict(tick=a["tick"],room=a["room"],version=a["version"],form=a["head"],steps=len(seq),
        origin=[a["x"],a["y"]],goal=[gx,gy],gap_before=distance(a),gap_after=distance(b),
        gap_min=min(map(distance,seq)),arc=length,turns=turns,bumps=sum(int(z["ceiling"])for z in seq),
        jump_inputs=sum(bool(z["mask"]&16) for z in seq),stage=a["stateMap"],
        same_support=b["ground"]==1 and a["to"]>=0 and b["from"]==a["to"],
        lost=max(0,b["damageTaken"]-a["damageTaken"]),kills=b["kills"]-a["kills"],
        maximum_horizon=max(z.get("depth",0)for z in seq))

def latency(values):
    if not values:return None
    v=sorted(values)
    return dict(n=len(v),mean=statistics.mean(v),p95=v[math.ceil(.95*len(v))-1],
                p99=v[math.ceil(.99*len(v))-1],maximum=max(v),sum=sum(v))
def analyze(folder):
    tape=(folder/"actions.bin").read_bytes()
    if len(tape)%4:raise ValueError("invalid input tape")
    rows=list(load(folder/"steering.tsv"))
    if not rows or "sampled" not in rows[0]:raise ValueError("need confirmed-coverage observation client")
    if any(z["tick"]<=u["tick"] for u,z in zip(rows,rows[1:])):raise ValueError("order")
    commands=readback=unseen=0
    joined={};counts={}
    for z in rows:
        t=z["tick"]
        if key_at(tape,t)!=z["mask"]:commands+=1
        if t>0:
            if z["sampled"]!=262143:unseen+=1
            elif key_at(tape,t-1)!=z["held"]:readback+=1
        if z["requested"]:joined[t]=tuple(z[k] for k in ("proposals","selected","touchdowns"))
    if commands or readback:raise ValueError(("input mismatch",commands,readback))
    with gzip.open(folder/"states.jsonl.gz","rb")as f:
        for line in f:
            z=json.loads(line)
            if z["frame"] in joined:
                value=tuple(z[k]for k in ("pathsTested","pathsChosen","pathsLanded"))
                if value!=joined[z["frame"]]:raise ValueError(("path counters",z["frame"],value,joined[z["frame"]]))
                counts[z["frame"]]=value
    if not counts:raise ValueError("no path counter overlap")
    terrain={}
    for k,g in groupby(load(folder/"geometry.tsv"),lambda x:(x["room"],x["version"])):
        shapes=sorted((z["shape"],*[round(z[m],4) if z[m] is not None else 0 for m in "abcd"])for z in g)
        if k in terrain:raise ValueError("geometry version reused")
        terrain[k]=hashlib.sha256(json.dumps(shapes,separators=(",",":")).encode()).hexdigest()
    contacts=[contact(rows,i) for i,z in enumerate(rows) if z["age"]==0 and z["requested"] and z["source"]>=0 and z["movement"]>=0 and z["ground"]]
    spans=[measure(x)for x in targets(rows)if len(x)>=24]
    for x in contacts+spans:x["layout"]=terrain.get((x["room"],x["version"]))
    jobs=[x for x in rows if x.get("planStage",0)>0]
    stats=dict(controls=len(tape)//4,rows=len(rows),requests=len(joined),counter_overlap=len(counts),
        max_counters=[max(u[j] for u in joined.values())for j in range(3)],command_mismatches=commands,readback_mismatches=readback,missing_coverage=unseen,
        contacts=dict(Counter(x["end"]for x in contacts)),goal_spans=len(spans),
        changed=sum(x["switched"]for x in contacts),outside_actions=sum(x["other_input"]for x in contacts),
        hit_ceiling=sum(x["ceiling"]for x in contacts),
        return_ceiling=sum(x["end"]=="returned" and x["ceiling"]for x in contacts),
        guided=sum(x["guided"]for x in contacts),calls=dict(Counter(z.get("planStage",0)for z in jobs)),
        horizons=dict(Counter(z["depth"]for z in jobs if z["planStage"]==1)),
        latency_us=latency([x["solveMicroseconds"] for x in jobs]),
        overrides=sum(z.get("proposedMask",-1)>=0 and z["mask"]!=z["proposedMask"]for z in rows))
    files={name:sha(folder/name) for name in ("actions.bin","steering.tsv","graph.tsv","geometry.tsv","states.jsonl.gz")}
    return dict(schema=1,tag=folder.parent.name,files=files,summary=stats,contacts=contacts,spans=spans,
                layouts={f"{i}.{j}":v for (i,j),v in terrain.items()})

def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument("folder",type=Path)
    args.add_argument("output",type=Path)
    a=args.parse_args()
    v=analyze(a.folder)
    with a.output.open("x",encoding="utf-8")as f:json.dump(v,f,indent=1,allow_nan=False,sort_keys=True,ensure_ascii=False)
    print(json.dumps(v["summary"],ensure_ascii=False))
if __name__=="__main__":main()
