"""Where an adjacent private allocation jump is seen, distinct from a new lifetime high."""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import math
from pathlib import Path
import struct

MIB = 1024 ** 2
CUTS = (16,32,64)
STEPS = ("between","sense","plan","journal","frame")
RECORD = struct.Struct("<iiqQQ")


def need(ok, description):
    if not ok:
        raise ValueError(description)


def sha(p):
    with p.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def phase(map_id, blocked, dialogue):
    if map_id == 0:
        return "missing"
    if dialogue:
        return "dialogue"
    return "blocked" if blocked else "present"


def interior(labels, t):
    return 0 < t < len(labels)-1 and labels[t-1]==labels[t]==labels[t+1]


def annotate(actor, names, keys):
    columns = ("tick","room","map","requested","blocked","dialogue","fixed","fixedAfter","globalDt")
    need(all(names.count(k)==1 for k in columns), "fields")
    indices = [names.index(k) for k in columns]
    tags = []
    idle = []
    rooms = []
    fixed = []
    for t,(row,k) in enumerate(zip(actor,keys,strict=True)):
        tick,room,scene,button,lock,dialogue,start,end,dt=(row[i] for i in indices)
        need(t==tick and k[0]==button and end>=start and math.isfinite(dt),"input")
        need(lock in (0,1) and dialogue in (0,1) and scene>=0,"scene")
        tags.append(phase(scene,lock,dialogue))
        idle.append(dt==0 and end==start)
        rooms.append(int(room))
        fixed.append(int(end-start))
    return tags,idle,rooms,fixed


def analyze(tags, idle, rooms, fixed, sample, hz):
    n=len(tags)
    need(n==len(idle)==len(rooms)==len(fixed)>0 and hz>0,"dimensions")
    peaks=collections.Counter()
    widths=collections.Counter()
    last=None
    trace=[]
    stats=[]
    runs=[]
    best=-1
    maximum=None
    running=None
    count=0
    for count,(t,j,stamp,private,high) in enumerate(sample,1):
        need(t<n and divmod(count-1,len(STEPS))==(t,j),"phase order")
        need(high>=private>=0,"private bound")
        tag=tags[t]
        if j==0 and tag=="missing":
            if running is None:
                running=dict(start=t,room=rooms[t],entry=private,enter_high=high,
                             peak=private,low=private,first=stamp,still=0,events=0)
            running["still"]+=int(idle[t])
        if j==0 and tag!="missing" and running is not None:
            running.update(end=t,ms=(stamp-running["first"])*1000/hz,exit=private,
                           net=private-running["entry"],gain=high-running["enter_high"],censored=False)
            runs.append(running)
            running=None
        if running:
            running["peak"]=max(private,running["peak"])
            running["low"]=min(private,running["low"])
        if last is None:
            base_high=high
        else:
            prior,amount,old=last
            need(stamp>=prior and high>=old,"counters")
            change=private-amount
            peaks[tag]+=high-old
            widths[tag]+=stamp-prior
            if abs(change)>=min(CUTS)*MIB:
                event=dict(t=t,slot=STEPS[j],room=rooms[t],label=tag,change=change,new_high=high-old,
                     interior=interior(tags,t),idle=idle[t],
                     stable=interior(tags,t) and all(idle[t-1:t+2]),inside=running["start"] if running else None)
                trace.append(event)
                if running is not None and abs(change)>=32*MIB:
                    running["events"]+=1
        if private>best:
            best=private;maximum=dict(t=t,room=rooms[t],slot=STEPS[j],label=tag,private=private,high=high,idle=idle[t])
        last=stamp,private,high
    need(count==n*len(STEPS),"terminal")
    if running:
        running.update(end=n,censored=True)
        runs.append(running)
    need(sum(peaks.values())==high-base_high,"high accounting")
    need(sum(x["end"]-x["start"] for x in runs)==tags.count("missing"),"missing denominator")
    for cutoff in CUTS:
        subset=[v for v in trace if abs(v["change"])>=MIB*cutoff]
        stats.append(dict(mib=cutoff,n=len(subset),growth=sum(v["change"]>0 for v in subset),
            new_max=sum(v["new_high"]>0 for v in subset),labels=dict(collections.Counter(v["label"] for v in subset)),
            inside=sum(v["label"]=="missing" and v["interior"] for v in subset),
            stable=sum(v["label"]=="missing" and v["stable"] for v in subset)))
    return dict(n=n,fixed_steps=sum(fixed),labels=dict(collections.Counter(tags)),
            idle=sum(idle),idle_missing=sum(q and k=="missing"for q,k in zip(idle,tags)),
            ms={k:v*1000/hz for k,v in widths.items()},start_high=base_high,end_high=high,
            new_high=dict(peaks),max_private=maximum,runs=runs,changes=trace,stats=stats)


def capture(folder, record):
    files={}
    for k in ("actor.columns","actor.f64","actions.bin","peak-intervals.bin"):
        h=sha(folder/k)
        need(record["files"][k]==h,k)
        files[k]=h
    header=(folder/"actor.columns").read_text("utf-8-sig").splitlines()
    names=header[0].split()
    body=struct.iter_unpack("<"+"d"*len(names),(folder/"actor.f64").read_bytes())
    tape=struct.iter_unpack("<I",(folder/"actions.bin").read_bytes())
    tags,idle,rooms,fixed=annotate(body,names,tape)
    raw=(folder/"peak-intervals.bin").read_bytes()
    hz,=struct.unpack_from("<q",raw)
    cost,ticks,step=struct.unpack_from("<qii",raw,len(raw)-16)
    need(hz==int(header[1]) and cost>=0 and step==0 and ticks==len(tags)==36000,"frequency and size")
    report=analyze(tags,idle,rooms,fixed,RECORD.iter_unpack(memoryview(raw)[8:-16]),hz)
    if "extremes" in record:
        new=[(v["t"],v["slot"],v["change"])for v in report["changes"] if abs(v["change"])>=32*MIB]
        need(new==[(v["tick"],v["phase"],v["jump_bytes"])for v in record["extremes"]],"earlier extrema")
    return dict(label=record["label"],files=files,**report)


def summarize(rows):
    result=collections.Counter()
    for row in rows:
        result.update(dict(episodes=1,n=row["n"],physical=row["fixed_steps"],periods=len(row["runs"]),
                missing=row["labels"].get("missing",0),idle_missing=row["idle_missing"],
                growth=row["end_high"]-row["start_high"],missing_growth=row["new_high"].get("missing",0),
                runs_with_events=sum(s["events"]>0 for s in row["runs"]),
                missing_peaks=int(row["max_private"]["label"]=="missing")))
        for counts in row["stats"]:
            suffix=str(counts["mib"])
            result.update({"n"+suffix:counts["n"],"inside"+suffix:counts["inside"],
             "missing"+suffix:counts["labels"].get("missing",0),"stable"+suffix:counts["stable"]})
    return dict(result)


def reconstruct(root):
    sources={};readings={}
    for filename,group in [("pool_response28.json","discovery"),("phasefull27_pulses.json","earlier")]:
        ref=root/"核验"/filename
        rows=json.loads(ref.read_bytes())["rows"]
        records=rows[-2:] if group=="discovery" else rows
        labels=[r["label"]for r in records]
        expected=(["poolrooms28_00","poolagain28a_00"] if group=="discovery" else ["phasefull27_%02d"%j for j in range(4)])
        need(labels==expected,"registered labels")
        sources[filename]=sha(ref)
        readings[group]=[capture(root/"实验"/r["label"]/"slot01",r)for r in records]
    return dict(code=sha(Path(__file__)),sources=sources,cohorts=readings,
        totals={k:summarize(v) for k,v in readings.items()},
        scope="A current private peak and a lifetime high differ. Time weights are intervals assigned to their endpoint phase. No new engine launch.")


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("root",type=Path)
    cli.add_argument("out",type=Path)
    args=cli.parse_args()
    data=reconstruct(args.root)
    with args.out.open("x",encoding="utf8")as f:
        json.dump(data,f,ensure_ascii=False,indent=1,sort_keys=True,allow_nan=False)
    print(data["totals"])
