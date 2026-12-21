"""Offline comparisons for complete matched initial states (Python 3.11+)."""
from __future__ import annotations
from collections import defaultdict
from math import ceil, comb, isfinite
from statistics import variance, median
from pathlib import Path
import json, csv, random, argparse

TERMINALS = {'victory','death','stalled','limit'}


def compare(rows, reference, new, seed=517001, precision=.1, bootstrap=10000):
    if reference == new or not 0 < precision < 1 or bootstrap < 1000:
        raise ValueError("check arm names, precision and bootstrap")
    table = defaultdict(dict)
    conditions = set()
    for r in rows:
        key = r["case"]
        arm = r["arm"]
        if arm not in (reference, new):
            continue
        if not key or not r["scenario"] or arm in table[key]:
            raise ValueError("missing or duplicated key")
        if r["status"] not in TERMINALS or r["verified"] != "1":
            raise ValueError("keep technical events outside the victory table")
        sec = float(r["play_seconds"])
        if not isfinite(sec) or sec < 0:
            raise ValueError("duration")
        table[key][arm] = (r["scenario"], int(r["status"]=="victory"), sec)
    if len(table)<2:
        raise ValueError("need at least two complete pairs to estimate variance")
    delta, times = [], []
    a = b = both = early_a = early_b = 0
    for key in sorted(table):
        pair = table[key]
        if set(pair)!={reference, new}:
            raise ValueError("unmatched "+key)
        (s,old,x),(s2,changed,y)=pair[reference],pair[new]
        if s!=s2 or s in conditions:
            raise ValueError("mismatched or repeated initial state "+key)
        conditions.add(s)
        delta.append(changed - old)
        a+=old
        b+=changed
        early_a+=int(old==1 and x<=3000)
        early_b+=int(changed==1 and y<=3000)
        if old and changed:
            both+=1
            times.append(y-x)
    n=len(delta)
    pos,neg=delta.count(1),delta.count(-1)
    p=min(1,2*sum(comb(pos+neg,j) for j in range(min(pos,neg)+1))/(1<<(pos+neg)))
    var=variance(delta)
    rng=random.Random(seed)
    ci=None
    if var>0:
        dist=sorted(sum(rng.choices(delta,k=n))/n for _ in range(bootstrap))
        ci=[dist[ceil(.025*bootstrap)-1],dist[ceil(.975*bootstrap)-1]]
    return dict(reference=reference,candidate=new,n=n,reference_wins=a,candidate_wins=b,
                changed_only=pos,reference_only=neg,both=both,neither=n-pos-neg-both,
                difference=(b-a)/n,paired_variance=var,interval=ci,exact_p=p,
                nominal_n=max(100,ceil(1.959964**2*var/precision**2)),
                reference_50=early_a,candidate_50=early_b,
                common_median_time_delta=median(times) if times else None)


def holm(p_values):
    order=sorted(p_values,key=p_values.get)
    high=0.
    result={}
    for j,key in enumerate(order):
        p=p_values[key]
        if not 0<=p<=1:
            raise ValueError("invalid p")
        high=max(high,min(1.,p*(len(order)-j)))
        result[key]=high
    return result


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("file",type=Path)
    parser.add_argument("reference")
    parser.add_argument("candidate")
    p=parser.parse_args()
    with p.file.open(encoding="utf-8-sig",newline="") as f:
        summary=compare(csv.DictReader(f),p.reference,p.candidate)
    print(json.dumps(summary,ensure_ascii=False,indent=2,allow_nan=False))

