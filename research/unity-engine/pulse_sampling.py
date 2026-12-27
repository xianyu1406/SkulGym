"""Subsample a verified, immutable five-mark trace. This is not a new client."""
from __future__ import annotations

import argparse
from pathlib import Path
import hashlib
import json

import numpy as np

MIB = 1 << 20
DELTA = 8*MIB
SLOTS = 5
PERIOD = 60*SLOTS


def changes(t):
    if not len(t) or len(t) % SLOTS:
        raise ValueError("incomplete five-mark series")
    values = t["private"].astype("i8")
    high = t["high"].astype("i8")
    if np.any(high < values) or np.any(values <= 0) or np.any(np.diff(high) < 0):
        raise ValueError("counters")
    return np.diff(values,prepend=values[0]),np.diff(high,prepend=high[0])


def triggers(t):
    """1 = periodic, 2 = substantial step, 4 = within five later marks."""
    current, crest = changes(t)
    hit = (abs(current)>=DELTA) | (crest>=DELTA)
    follow = np.zeros(len(t),dtype=bool)
    for lag in range(1,SLOTS+1):
        follow[lag:] |= hit[:-lag]
    return ((np.arange(len(t))%PERIOD==0).astype("i4") + 2*hit + 4*follow).astype("i4")


def losses(peaks, ceiling):
    loss = (ceiling-np.array(peaks,dtype="i8")) / MIB
    if not loss.size or np.any(loss<0):
        raise ValueError("peak reference")
    return dict(count=len(loss),minimum=float(loss.min()),median=float(np.median(loss)),
                maximum=float(loss.max()),over32=int((loss>32).sum()),phase=list(map(float,loss)))


def every(t, stride):
    """All offsets measured in marks, plus a subset at control entry."""
    if not 1<=stride<=len(t):
        raise ValueError("sampling period")
    top = int(t["high"][-1])
    rows = {}
    for column in ("private","high"):
        x=t[column]
        m=np.array([x[i::stride].max() for i in range(stride)],dtype="i8")
        endpoints = np.maximum(m,max(x[0],x[-1]))
        rows[column] = dict(fixed=losses(m,top),with_ends=losses(endpoints,top))
        if stride%SLOTS==0:
            rows[column]["at_entry"] = losses(m[::SLOTS],top)
    return rows


def survey(t):
    key=triggers(t)
    magnitude, rise=changes(t)
    high=int(t["high"][-1])
    selected=key>0
    largest=int(rise.argmax())
    return dict(samples=len(t),peak_mib=high/MIB,largest_index=largest if rise[largest]>0 else None,
                schedules={str(dt):every(t,dt) for dt in (600,300,50,5,1) if dt<=len(t)},
                selection=dict(points=int(selected.sum()),spikes=int(np.count_nonzero(key&2)),
                    share=float(selected.mean()),crest_included=bool(selected[largest]) if rise[largest]>0 else None,
                    extreme_missed=int(np.count_nonzero(~selected & (abs(magnitude)>=32*MIB))),
                    current_loss=(high-int(t["private"][selected].max()))/MIB,
                    high_loss=(high-int(t["high"][selected].max()))/MIB))


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def measure(root, tag):
    from peak_phase import parse
    from actor_review import load_actor
    if not tag.isascii() or not tag.replace("_","").isalnum():
        raise ValueError("tag")
    summary=root/"核验"/(tag+"_pulses.json")
    design=root/"核验"/(tag+"_peaks.json")
    refs=json.loads(summary.read_bytes())
    q=json.loads(design.read_bytes())
    if (not q["technical"] or q["stage"]!="rooms" or sha(design)!=refs["source"] or
            refs["tag"]!=tag or refs["spec"]!=sha(root/"work"/(tag+".json"))):
        raise ValueError("verification")
    data=[]
    for entry,prior in zip(q["rows"],refs["rows"],strict=True):
        label=entry["label"]
        if (not label.startswith(tag+"_") or not label[len(tag)+1:].isdigit() or
                label!=prior["label"] or not entry["data"]["active"]):
            raise ValueError("sample scope")
        loc=root/"实验"/label/"slot01"
        path=loc/"peak-intervals.bin"
        if not all(sha(loc/k)==prior["files"][k] for k in ("actor.columns","actor.f64","actor.labels",path.name)):
            raise ValueError("different motion sample")
        frame,hz,_,_=load_actor(loc)
        if not len(frame["tick"])==entry["measurement"]["frames"]==prior["frames"]:
            raise ValueError("different controls")
        _,raw=parse(path.read_bytes(),prior["frames"],hz)
        finding=survey(raw)
        x=prior["excursion"]["crest"]
        if finding["largest_index"]!=(x["index"] if x else None):
            raise ValueError("crest check")
        data.append(dict(label=label,sha=sha(path),case=entry["case"],**finding))
    return dict(verification=sha(summary),program=sha(Path(__file__)),rows=data,
                scope="All deterministic offsets within each existing trace. Loss relative to the final internal high, not exit.")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root",type=Path)
    parser.add_argument("tag")
    parser.add_argument("output",type=Path)
    args=parser.parse_args()
    output=measure(args.root,args.tag)
    if args.output.exists():
        if output!=json.loads(args.output.read_bytes()):
            raise ValueError("previous result differs")
    else:
        with args.output.open("x",encoding="utf8") as f:
            json.dump(output,f,allow_nan=False,sort_keys=True,separators=(",",":"))
    print("clients",len(output["rows"]))
