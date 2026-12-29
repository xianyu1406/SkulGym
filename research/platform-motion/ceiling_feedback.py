"""Calibrate head clearance only on earlier accepted measurements.
Movement predictions and future classification intentionally have different arguments.
"""
from __future__ import annotations

from collections import Counter, defaultdict
from statistics import median
import hashlib
import json
import math
import struct

from crossing_time import check, eligibility, layers, single, HEAD, DECK

SCALE=1024
LABELS=("base","extent","median_end","median_extent","upper_end","upper_extent",
        "median_untrimmed","upper_untrimmed")


def f(x):
    return struct.unpack("<f",struct.pack("<f",x))[0]


def layout(scene):
    parts=[]
    xx=[]
    yy=[]
    for l,r,v,role in scene["lines"]:
        check(role in (-1,1,2,3), "unknown geometry type")
        if role==3:
            a,b,c,d=v,l,v,r
        else:
            a,b,c,d=l,v,r,v
        parts.append(("edge",int(role),a,b,c,d))
        xx.extend((a,c));yy.extend((b,d))
    for b in scene["ground"].values():
        left,right,height,flags=DECK.unpack(b)
        parts.append(("deck",flags,left,height,right,height))
        xx.extend((left,right));yy.append(height)
    if not xx:
        return None
    ox,oy=min(xx),min(yy)
    motion=sorted((k,m,round((a-ox)*SCALE),round((b-oy)*SCALE),round((c-ox)*SCALE),round((d-oy)*SCALE))
                  for k,m,a,b,c,d in parts)
    return hashlib.sha256(json.dumps(motion,separators=(",",":")).encode("ascii")).hexdigest()


def tolerance_step(step, later, terrain):
    original=eligibility(step,later,terrain)
    if original!="boundary":
        return original,False
    if any(abs(step[k]-later[k])>1/SCALE for k in ("width","height")):
        return original,False
    # Only test eligibility with equal dimensions. Do not alter either actual head position.
    result=eligibility(step,dict(later,width=step["width"],height=step["height"]),terrain)
    return result,result=="ok"


def inputs(history, controls, geography):
    groups=defaultdict(list)
    included={}
    counts=Counter()
    for span in history:
        eligible=span["group"]=="different" and span["stop"]=="land"
        origin=span["t"]
        for t in range(origin,origin+span["through"]):
            a=controls[t];b=controls[t+1];key=(a["room"],a["version"])
            reason,minor=tolerance_step(a,b,geography.get(key))
            if reason!="ok":
                counts[reason]+=1
                continue
            check(t not in included,"repeated observation")
            groups[key].append(single(a))
            included[t]=dict(point=t,origin=origin,minor=minor,episode=eligible,
                             label=bool(b["ceiling"]),head=a["head"],**layers(a))
    encoded=[HEAD.pack(276830,len(groups))]
    for k,frames in groups.items():
        encoded.extend((geography[k]["bytes"],struct.pack("<i",len(frames)),*frames))
    check(sum(counts.values()) + len(included)==sum(v["through"] for v in history),"all observations")
    return b"".join(encoded),included,dict(counts)


def received_gap(a, b, prediction, caps):
    """Training only. All body distance values come from the completed interval."""
    if a["ceiling"] or not b["ceiling"]:
        return None
    high=b["y"]+b["height"]
    left=min(a["x"]-a["width"],b["x"]-b["width"])
    right=max(a["x"]+a["width"],b["x"]+b["width"])
    candidates=[(abs(c-high),c-high,c) for l,r,c in caps if left<r and right>l and abs(c-high)<=b["height"]*.25]
    if not candidates:
        return None
    _,residual,y=min(candidates)
    return (residual,y-(prediction["free_y"]+a["height"]))


def train(examples):
    data=[]
    for q in examples:
        check(q["source"]=="development","only calibration sessions")
        if q["measured"] is None:
            continue
        data.append(q)
    check(len(data)>=10 and len({s["sample"] for s in data})>=2,"no stable training coverage")
    body_gap=[x["measured"][0] for x in data]
    projected=sorted(x["measured"][1] for x in data)
    check(all(math.isfinite(v)for v in body_gap+projected),"non-finite observations")
    a=f(max(f(.017),median(body_gap)))
    b=f(max(a,projected[math.ceil(.95*len(projected))-1]))
    return dict(n=len(data),sites=len({s["sample"]for s in data}),miss=len(examples)-len(data),
                actual_median=median(body_gap),projection_p95=projected[math.ceil(.95*len(projected))-1],
                base=f(.017),central=a,upper=b)


def predict(actor, model_x, model_y, dy, caps, calibration):
    """Input is the present actor and the unconstrained single-step projection only."""
    if dy<=0:
        return 0
    now=f(actor["x"]);w=f(actor["width"]);height=f(actor["height"])
    head=f(f(actor["y"])+height)
    later=f(f(model_y)+height)
    end_left=f(model_x-w);end_right=f(model_x+w)
    left=f(min(now,model_x)-w);right=f(max(now,model_x)+w)
    flags=0
    for l,r,y in caps:
        if head>f(y+f(.022)):
            continue
        lo=f(l+f(.012));hi=f(r-f(.012))
        end=end_left<hi and end_right>lo
        span=left<hi and right>lo
        whole=left<r and right>l
        if not whole:
            continue
        for j,k in enumerate(("base","central","upper")):
            near=later>=f(y-calibration[k])
            if near and end:flags|=1<<(j*2)
            if near and span:flags|=1<<(j*2+1)
            if near and j:flags|=1<<(j+5)
    return flags


def aftermath(t, rows):
    """Unobserved post-states stay unknown. The flag is not a causal label."""
    peak=rows[t+1]
    chain=[peak]
    for j in (t+2,t+3):
        r=rows.get(j);last=chain[-1]
        if r is None or any(r[k]!=peak[k]for k in ("head","room","version")):
            return "unknown"
        if (r["held"]!=last["masked"] or r["sampled"]!=262143 or r["lock"] or
              not r["ready"] or last["masked"] & ~3 or last["evade"] or r["evade"] or
              last["activity"]!=r["activity"] or abs(r["height"]-peak["height"])>1/SCALE):
            return "unknown"
        chain.append(r)
    return "continued" if max(v["y"] for v in chain[1:])>peak["y"]+1/SCALE else "no_rise"


def floors(maps):
    res={}
    for k,v in maps.items():
        res[k]=dict(lines=[(f(a),f(b),f(c))for a,b,c,d in v["lines"] if d==-1],
                    fingerprint=v["layout"],relative=layout(v))
    return res


def calibration_inputs(name, controls, forecast, surfaces):
    examples=[]
    for p in forecast:
        if p["episode"] and p["primary"] and p["label"] and not p["minor"]:
            t=p["point"];a=controls[t];b=controls[t+1]
            caps=surfaces[(a["room"],a["version"])]["lines"]
            examples.append(dict(source="development",sample=name,t=t,measured=received_gap(a,b,p,caps)))
    return examples


def verify(name, controls, forecast, surfaces, model, ok, clean, train_ref):
    values=[]
    for row in forecast:
        t=row["point"]
        a=controls[t]
        scene=surfaces[(a["room"],a["version"])]
        decision=predict(a,row["estimated_x"],row["free_y"],row["free_vy"],scene["lines"],model)
        check(bool(decision&1)==bool(row["prediction"]&1) and bool(decision&2)==bool(row["prediction"]&4),
              "C# endpoint and envelope agreement")
        if not row["episode"] or not row["primary"]:
            continue
        selected=dict(sample=name,t=t,origin=row["origin"],head=a["head"],label=row["label"],
                      layout=scene["fingerprint"],shape=scene["relative"],prediction=decision,
                      minor=row["minor"],guided=row["guided"],ordinary=row["simple"],approved=ok,clean=clean,
                      new_head=a["head"]not in train_ref["heads"],new_layout=scene["fingerprint"]not in train_ref["full"],
                      new_relative=scene["relative"]not in train_ref["relative"])
        selected["after"]=aftermath(t,controls) if row["label"] else None
        values.append(selected)
    return values


def measures(data):
    out={}
    actual=sum(d["label"]for d in data)
    for j,k in enumerate(LABELS):
        hits=extra=lost=bad=bad_added=bad_removed=0
        follow=Counter()
        for x in data:
            ref=bool(x["prediction"]&1);positive=bool(x["prediction"]&(1<<j))
            if x["label"]:
                hits+=int(positive)
                extra+=int(positive and not ref);lost+=int(ref and not positive)
                if positive:follow[x["after"]]+=1
            else:
                bad+=int(positive)
                bad_added+=int(positive and not ref);bad_removed+=int(ref and not positive)
        out[k]=dict(tp=hits,fp=bad,fn=actual-hits,added=extra,lost=lost,fp_added=bad_added,
                    fp_removed=bad_removed,after=dict(follow))
    return dict(n=len(data),sessions=len({v["sample"]for v in data}),heads=len({v["head"]for v in data}),
                scenes=len({v["shape"]for v in data}),actual=actual,
                post=dict(Counter(v["after"]for v in data if v["label"])),variants=out)


def study(all_rows):
    exact=[r for r in all_rows if not r["minor"]]
    approved=[r for r in exact if r["approved"]]
    groups=dict(primary=approved,complete=exact,normal=[r for r in approved if r["clean"]],
            excluded=[r for r in exact if not r["approved"]],expanded=[r for r in all_rows if r["approved"]])
    for name in ("new_head","new_layout","new_relative","ordinary","guided"):
        groups[name]=[r for r in approved if r[name]]
    result={group:measures(v) for group,v in groups.items()}
    for key in ("sample","head","shape"):
        parts=defaultdict(list)
        for r in approved:
            parts[r[key]].append(r)
        result["by_"+key]={k:measures(v)for k,v in parts.items()}
    return result
