"""Relate asynchronous lifecycle and control markers without filling missing gameplay."""
from __future__ import annotations
import collections
import csv
import struct
from pathlib import Path

KINDS={"begin","observation","entered","load-start","load-end","export","settle","quit","cleanup-start","cleanup-end","close"}


def need(flag,why):
    if not flag:
        raise ValueError(why)


def check(tape,marks):
    n=len(tape)
    need(n>0 and len(marks)>=4 and marks[0]["kind"]=="begin"and marks[-1]["kind"]=="close","lifecycle")
    counts=collections.Counter()
    obs=[]
    last=-1
    for v in marks:
        kind=v["kind"];counts[kind]+=1
        need(kind in KINDS and last<=v["offset"] and 0<=v["done"]<=n,"sequence")
        last=v["offset"]
        k=v["last_tick"]
        need(-1<=k<n and v["observations"]==k+1,"control clock")
        if k>=0:
            need(tape[k]==v["button"],"button readback")
        if kind=="observation":
            need(k==v["tick"]==v["done"] and v["dialogue"] in (0,1) and v["blocked"] in (0,1),"observation")
            need(not obs or obs[-1]["tick"]<v["tick"],"control order")
            obs.append(v)
        if kind in ("export","quit","cleanup-start","cleanup-end","close"):
            need(k==n-1 and v["done"]==n,"terminal marker")
    need(counts["begin"]==counts["close"]==counts["quit"]==1 and counts["export"]>=1,"entry and exit")
    need(counts["cleanup-start"]==counts["cleanup-end"]<=1,"cleanup count")
    need({x["tick"]for x in obs}.issuperset(range(0,n,120)),"heartbeat")
    by_kind={r["kind"]:r for r in marks}
    need(by_kind["quit"]["offset"]>=by_kind["export"]["offset"],"export order")
    if counts["cleanup-start"]:
        need(by_kind["quit"]["offset"]<=by_kind["cleanup-start"]["offset"]<=by_kind["cleanup-end"]["offset"],"cleanup order")
    return obs,by_kind,dict(counts)


def inactive(v):
    return bool(v["blocked"] or v["dialogue"] or not v["map"])


def windows(n,obs):
    spans=[]
    for i,o in enumerate(obs):
        if inactive(o) and (not i or not inactive(obs[i-1])):
            spans.append(dict(start=o["tick"],start_room=o["room"],start_map=o["map"],start_at=o["offset"]))
        if spans and not inactive(o) and "end"not in spans[-1]:
            spans[-1].update(end=o["tick"],ready_at=o["offset"],room=o["room"],map=o["map"],censored=False)
    if spans and "end"not in spans[-1]:
        spans[-1].update(end=n,censored=True)
    for span in spans:
        a,b=span["start"],span["end"]
        active=[v for v in obs if a<=v["tick"]<b]
        span.update(controls=b-a,missing_map=any(not x["map"]for x in active),
                    observed_maps=list(dict.fromkeys(x["map"] for x in active if x["map"])),
                    room_ids=list(dict.fromkeys(x["room"]for x in active)))
        if not span["censored"]:
            span["wall_ticks"]=span["ready_at"]-span["start_at"]
    return spans


def locate(markers,observations,callback,hz):
    t=callback["offset"]
    at=callback["tick"]
    prior=[m for m in markers if m["offset"]<=t]
    future=[m for m in markers if m["offset"]>t]
    prev=prior[-1] if prior else None
    target=[m for m in observations if m["offset"]>t and not inactive(m)]
    q=next(m for m in markers if m["kind"]=="quit")
    s=next((m for m in markers if m["kind"]=="cleanup-start"),None)
    e=next((m for m in markers if m["kind"]=="cleanup-end"),None)
    return dict(phase=callback["phase"],last_tick=at,completed=callback["completed"],room=callback["room"],
        during_application=callback["active"],after_control=callback["after_controls"],after_quit=t>=q["offset"],
        signed_since_quit_ms=(t-q["offset"])*1000/hz,
        since_cleanup_start_ms=(t-s["offset"])*1000/hz if s else None,
        since_cleanup_end_ms=(t-e["offset"])*1000/hz if e else None,
        prior=prev["kind"]if prev else None,next=future[0]["kind"]if future else None,
        prior_pending=prev["pending"]if prev else None,next_ready=target[0]["tick"]if target else None)


def observe(folder):
    import exception_headings as issues
    from exception_trace import notifications,digest,read
    tape=[v[0]for v in struct.iter_unpack("<I",(folder/"actions.bin").read_bytes())]
    n=len(tape)
    path=folder/"transition-watch.tsv"
    with path.open(encoding="utf-8-sig")as f:
        raw=list(csv.DictReader(f,delimiter="\t"))
    marks=[{k:int(v) if k not in ("kind","map")else v for k,v in r.items()}for r in raw]
    obs,by_kind,counts=check(tape,marks)
    receipt=notifications(folder,tape)
    hz=int((folder/"events.count").read_text("utf-8-sig").split()[0])
    file,=(folder/"logs").glob("player-*.log")
    study=issues.inspect(file)
    timeline=study["timeline"]
    need(timeline is not None and n==read(folder/"episode.json")["end"]["frame"],"terminal exposure")
    covered=bool(timeline["verified"]and timeline["missed"]==0 and len(timeline["paired"])==study["total"])
    times=[]
    if covered:
        for event in timeline["paired"]:
            m=event["callback"]
            times.append(dict(method=m["method"],line=event["source"],**locate(marks,obs,m,hz)))
    intervals=windows(n,obs)
    final=intervals[-1]if intervals and intervals[-1]["censored"]else None
    return dict(valid=covered,controls=n,hz=hz,records=len(marks),counts=counts,intervals=intervals,final=final,
                boundaries=[r for r in marks if r["kind"]!="observation"],last=obs[-1],exception_count=study["total"],alerts=study,
                timing=times,source=digest(path),code=digest(Path(__file__)),callbacks=receipt,
                scope="Times are observed at host callbacks; no earlier state or future outcome has been inferred.")
