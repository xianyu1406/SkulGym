"""Compare event-sampled controller trajectories without assuming equal random timing.

Command word i is selected after observing frame i. If that word first
differs, the samples at i are still pre-intervention. Later frames need not
represent the same physical situation. Missing observations are not matches.
"""
from __future__ import annotations
import gzip
import hashlib
import itertools
import json
import math
import struct
from pathlib import Path


BLOCKS={
    "stage": "seed room chapter map stage node path difficulty normalFlag blocked dialogue cleared",
    "body": "footX footY x y hp maxHp shield",
    "encounter": "damage taken kills bossKills enemyCount",
    "player": "skull rank nextSkull otherRank essence skill1 skill2 traits items slots inscriptions tech",
    "resources": "gold bones darkQuartz wins revives",
    "decisions": "policyAction why",
    "previous_input": "held pressed released sampled",
}
FIELDS={k:v.split()for k,v in BLOCKS.items()}


def digest(p):
    with Path(p).open("rb")as f:
        return hashlib.file_digest(f,"sha256").hexdigest()


def tape(raw):
    if not raw or len(raw)%4:
        raise ValueError("control length")
    words=[x for x, in struct.iter_unpack("<I",raw)]
    if any(w>262143 or w&3==3 or w&12==12 for w in words):
        raise ValueError("command conflict")
    return words


def clean(value):
    if isinstance(value,list):
        return all(clean(z)for z in value)
    if isinstance(value,dict):
        return all(clean(z)for z in value.values())
    return value is None or isinstance(value,(str,int,bool)) or isinstance(value,float) and math.isfinite(value)


def collect(rows,controls,fields=FIELDS):
    seen={}
    previous=-1
    required=set(itertools.chain.from_iterable(fields.values()))
    for r in rows:
        t=r["frame"]
        if type(t)!=int or not previous<t<len(controls) or r.get("sensorError"):
            raise ValueError("state order, stop or sensor")
        if t and r["sampled"]==262143 and r["held"]!=controls[t-1]:
            raise ValueError("actual input mismatch")
        if not required.issubset(r):
            raise ValueError("missing state keys "+",".join(sorted(required-set(r))))
        state={name:r[name] for name in required}
        if not clean(state):
            raise ValueError("nonfinite state")
        seen[t]=state
        previous=t
    if 0 not in seen:
        raise ValueError("no initial state")
    return seen


def trajectory(path):
    t=path/"actions.bin"
    p=path/"states.jsonl.gz"
    commands=tape(t.read_bytes())
    with gzip.open(p,"rb")as source:
        states=collect(map(json.loads,source),commands)
    return dict(actions=commands,states=states,files={t.name:digest(t),p.name:digest(p)})


def compare(a,b,fields=FIELDS):
    one,two=a["actions"],b["actions"]
    n=min(len(one),len(two))
    if n<=0:
        raise ValueError("no common input range")
    first=next((i for i in range(n)if one[i]!=two[i]),n)
    overlap={t for t in a["states"]if t<n}&set(b["states"])
    before=sorted(t for t in overlap if t<=first)
    if not before or before[0]!=0:
        raise ValueError("no initial pair")
    spans={}
    for group,keys in fields.items():
        differences=[]
        for t in before:
            lhs=a["states"][t]
            rhs=b["states"][t]
            changed=[k for k in keys if lhs[k]!=rhs[k]]
            if changed:
                differences.append((t,changed))
        spans[group]=dict(differing=len(differences),
             first=None if not differences else differences[0][0],
             first_fields=[] if not differences else differences[0][1])
    exact=all(x["first"] is None for x in spans.values())
    total_prefix=min(n,first+1)
    return dict(lengths=[len(one),len(two)],same_commands=one==two,prefix=first,
                first_change=first if first<n else None,
                first_commands=[one[first],two[first]] if first<n else None,
                frames_in_scope=total_prefix,observed_both=len(before),unobserved_pair=total_prefix-len(before),
                last_observed=before[-1],same_projected_samples=exact,groups=spans,
                strict_trace_match=bool(one==two and exact and set(a["states"])==set(b["states"])),
                coverage="Only observed projected fields, through and including the first divergent command's input state.")


def compare_set(items):
    report=[]
    if len(items)<2 or len({x[0]for x in items})!=len(items):
        raise ValueError("unique episodes")
    for (a,arm,p),(b,branch,q) in itertools.combinations(items,2):
        if type(arm)!=bool or type(branch)!=bool:
            raise ValueError("arm")
        report.append(dict(left=a,right=b,kind="control"if arm and branch else "observer"if not arm and not branch else "cross",
                           **compare(p,q)))
    return report
