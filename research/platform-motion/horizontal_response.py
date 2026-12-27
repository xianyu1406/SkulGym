"""Can already observed directional motion change the prior for a new command?

No target label is supplied to the live estimator. A correction is made only
after observing the next physical state. The standalone trial never plays.
"""
from __future__ import annotations
from collections import defaultdict, deque, namedtuple
import argparse
import csv
import json
import math
from pathlib import Path
from statistics import median, fmean
import struct
import time

from actuation import Counts
from actuation_trace import read, digest, emit, validate_shape


class Response:
    """A short window of observed responses and a location-free speed model."""
    def __init__(self):
        self.speeds = defaultdict(lambda: deque(maxlen=19))
        self.samples = deque(maxlen=6)
        self.direction = 0

    def update(self, actor, sign, dx, steady):
        if sign not in (1,-1) or not actor or not math.isfinite(dx):
            raise ValueError("direction or motion")
        if self.direction != sign:
            self.samples.clear()
        speeds = self.speeds[actor]
        stride = median(speeds) if speeds else 5./60
        fraction = min(1., max(0.,sign*dx/stride))
        self.samples.append(fraction)
        if steady and 2.25/60 < sign*dx < 10.5/60:
            speeds.append(sign*dx)
        self.direction = sign

    def reset(self):
        self.samples.clear()
        self.direction = 0

    def prior(self):
        n=len(self.samples)
        if not n:
            return .7,.7
        s=sum(self.samples)
        return (1.4+s)/(2+n),(1.4+n-s)/(2+n)


class Levels:
    def __init__(self):
        self.modes=defaultdict(Counts)
        self.local=defaultdict(Counts)
        self.count=0

    def predict(self,mode,actor,prior):
        if not 0<=prior<=1:
            raise ValueError("prior")
        if mode in self.modes:
            prior=self.modes[mode].predict(prior)
        pair=mode,actor
        if pair in self.local:
            prior=self.local[pair].predict(prior)
        return prior

    def confirm(self,mode,actor,y):
        if type(y) is not bool:
            raise ValueError("observation")
        self.modes[mode].observe(y)
        self.local[mode,actor].observe(y)
        self.count+=1


Body=namedtuple("Body","tick room version actor action mask held valid ground wall ceiling evade x y requested")


def direction(mask):
    return 1 if mask&3==2 else -1 if mask&3==1 else 0


class Estimator:
    """Update on the new state first. Predict before seeing its successor."""
    def __init__(self):
        self.response=Response()
        self.narrow=Levels()
        self.wide=Levels()
        self.prev=None

    def observe(self, b):
        a=self.prev
        if a and a.tick>=b.tick:
            raise ValueError("order")
        self.prev=b
        linked=(a and a.tick+1==b.tick and a.room==b.room and a.actor==b.actor
                and a.valid and b.valid and a.mask==b.held and not a.ceiling and not b.ceiling)
        if (linked and a.actor and a.ground and a.mask&16 and not a.held&16
                and not a.mask&~27 and (not b.ground or abs(b.y-a.y)<.06)):
            self.wide.confirm(a.action,a.actor,not b.ground)
            if a.requested:
                self.narrow.confirm(a.action,a.actor,not b.ground)
        if (linked and a.actor and a.version==b.version and a.action==b.action
                and a.ground and b.ground and not (a.evade or b.evade or a.wall or b.wall)
                and a.mask in (1,2)):
            d=direction(a.mask)
            self.response.update(a.actor,d,b.x-a.x,a.held==a.mask)
        else:
            self.response.reset()

    def predict(self):
        if self.prev is None:
            raise RuntimeError("a starting state is required")
        b=self.prev
        forward,reverse=self.response.prior()
        predictions={}
        for key,system in (("nav", self.narrow),("all",self.wide)):
            for tag,p in (("base",.7),("move",forward),("reverse",reverse)):
                predictions[key+"_"+tag]=system.predict(b.action,b.actor,p)
        return dict(tick=b.tick,key=b.mask,ages=len(self.response.samples),
                    prior=forward,inverse=reverse,nav_count=self.narrow.count,all_count=self.wide.count,
                    predictions=predictions)


HEADER=("tick room version x y vx vy width height ground left right ceiling dash evade swap "
        "visible focused held mask requested").split()
METHODS=("nav_base","nav_move","nav_reverse","all_base","all_move","all_reverse")


def decode(path, tape):
    with path.open(encoding="utf-8-sig") as f:
        reader=csv.reader(f,delimiter="\t")
        header=next(reader)
        # Wall-left is column 10. Two older builds also used 'left' for
        # a second departure column, so do not use DictReader for this bit.
        if (header[:21]!=HEADER or header[36:44]!=["head","sampled","air","jump","dt","action","inputLock","actorReady"]
                or header[54]!="shownHp"):
            raise ValueError("trace schema")
        for r in reader:
            if len(r)!=len(header):
                raise ValueError("truncated row")
            tick=int(r[0])
            if not 0<=tick<len(tape)//4 or int(r[19])!=struct.unpack_from("<I",tape,4*tick)[0]:
                raise ValueError("input")
            if any(r[k]not in ("0","1")for k in (9,10,11,12,14,20,42,43)):
                raise ValueError("flag")
            ok=r[37]=="262143" and r[42]=="0" and r[43]=="1" and float(r[7])>.04 and float(r[8])>.2 and float(r[54])>0
            yield Body(tick,int(r[1]),int(r[2]),r[36],r[41],int(r[19]),int(r[18]),ok,
                       r[9]=="1",r[10]=="1" or r[11]=="1",r[12]=="1",r[14]=="1",float(r[3]),float(r[4]),r[20]=="1")


def evaluate(rows):
    metrics={}
    for key in METHODS:
        per=defaultdict(list)
        caught=wrong=late=0
        for r in rows:
            p=r["predictions"][key]
            if not 0<=p<=1 or type(r["departed"]) is not bool:
                raise ValueError("probability or label")
            per[r["episode"]].append((p-int(r["departed"]))**2)
            if p<=.2:
                wrong+=int(r["departed"])
                caught+=int(not r["departed"])
                late+=int(r["later"]=="departed")
        small={k:fmean(x) for k,x in per.items()}
        metrics[key]=dict(n=len(rows),score=fmean(small.values()) if small else None,
              weighted=fmean(t for x in per.values()for t in x) if per else None,by_run=small,
              caught=caught,wrong=wrong,late=late)
    return dict(runs=len(set(t["episode"]for t in rows)),n=len(rows),available=sum(t["ages"]>0 for t in rows),
        stayed=sum(not t["departed"] for t in rows),metrics=metrics)


def summarize(all_rows):
    results={}
    for level in ("all","after","discovery","same","other","prior_outside"):
        selected=[r for r in all_rows if level=="all" or level==r["group"] or
                  level=="after" and r["group"]!="discovery"]
        parts=dict(all=selected,first=[r for r in selected if r["first"]],
                   first_visible=[r for r in selected if r["first"] and r["ages"]>0],
                   visible=[r for r in selected if r["ages"]>0],
                   absent=[r for r in selected if not r["ages"]],
                   repeat=[r for r in selected if r["repeat"]],
                   unfamiliar=[r for r in selected if r["novel"]])
        results[level]={key:evaluate(rows)for key,rows in parts.items()}
    return results


def process(source,root):
    names=("departure103.json","departure103.events.json","departure105.report.json","departure105.tsv")
    inputs={p:digest(source/p) for p in names}
    s=read(source/names[0])
    validate_shape(s)
    old=read(source/names[2])
    if not old["matched"] or old["bindings"]["events"]!=inputs[names[1]] or old["bindings"]["check"]!=inputs[names[3]]:
        raise ValueError("existing alignment")
    reference=read(source/names[1])
    repeat=set(map(tuple,old["repeats"]))
    with (source/names[3]).open(encoding="utf-8-sig") as f:
        pairs={(v["episode"],int(v["tick"])):v for v in csv.DictReader(f,delimiter="\t")}
    events={(v["episode"],v["tick"]):v for v in reference}
    if len(reference)!=len(pairs) or set(events)!=set(pairs):
        raise ValueError("forecast pairs")
    predictions=[]
    error=0.
    for tag,entry in sorted(s["source"].items()):
        folder=root/tag/"play-0001"
        for name in ("steering.tsv","actions.bin"):
            if digest(folder/name)!=entry["files"][name]:
                raise ValueError("source identity")
        model=Estimator()
        tape=(folder/"actions.bin").read_bytes()
        for row in decode(folder/"steering.tsv",tape):
            model.observe(row)
            k=tag,row.tick
            if k not in events:
                continue
            pred=model.predict()
            base,truth=events.pop(k),pairs.pop(k)
            if (row.mask!=base["mask"] or row.actor!=base["form"] or row.action!=base["action"]
                    or pred["nav_count"]!=int(truth["narrowCount"]) or pred["all_count"]!=int(truth["wideCount"])):
                raise ValueError("counter divergence "+str(k))
            estimates=pred["predictions"]
            error=max(error,abs(estimates["nav_base"]-float(truth["narrow"])),abs(estimates["all_base"]-float(truth["wide"])))
            if error>1e-5:
                raise ValueError("probability divergence "+str(k))
            if pred["ages"]==0 and any(len(set(estimates[h+"_"+m]for m in ("base","move","reverse")))!=1 for h in ("nav","all")):
                raise ValueError("missing feedback intervention")
            predictions.append(dict(**pred,episode=tag,repeat=k in repeat,
                novel=bool(base["new_actor"] and base["new_layout"]),
                **{v:base[v]for v in ("first","departed","later","group")}))
    if events or pairs:
        raise ValueError("coverage")
    result=summarize(predictions)
    for group in ("all","after","prior_outside","other","same","discovery"):
        for section in ("all","repeat","first"):
            for previous,key in (("nested","nav_base"),("wide","all_base")):
                margin=old["groups"][group][section]["models"][previous]
                found=result[group][section]["metrics"][key]
                if margin["n"]!=found["n"] or (found["n"] and abs(margin["macro"]-found["score"])>1e-5):
                    raise ValueError("reference score")
    return dict(groups=result,max_replay_error=error,inputs=inputs,code=digest(Path(__file__)),
                scope="Previously exposed action histories only. No change to a button or training parameters."),predictions


if __name__=="__main__":
    arg=argparse.ArgumentParser(description=__doc__)
    for k in ("source","streams","summary","rows"):
        arg.add_argument(k,type=Path)
    opt=arg.parse_args()
    start,cpu=time.perf_counter(),time.process_time()
    summary,items=process(opt.source,opt.streams)
    emit(summary,opt.summary)
    emit(items,opt.rows)
    print("states",len(items),"elapsed",round(time.perf_counter()-start,3),"cpu",round(time.process_time()-cpu,3))
