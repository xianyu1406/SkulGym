"""Compare the exact output fields of planner checkpoints, never relax the strict reader.

A component's numeric difference, a changed chosen action and a different
world outcome have separate denominators. The last is not observed here.
"""
from __future__ import annotations

import base64
import collections
import math
import struct

LAYOUT = (
    ("iiii", ("source","target","operation","index")),
    ("fff", ("origin","goal","price")),
    ("iiii", ("second","dash","delay","frames")),
    ("fffff", ("departure","aim","arrival","first_cost","lane")),
    ("B",("valid",)),
    ("fiBB",("total","depth","complete","boundary")),
    ("iiiiiiiii",("steps","shots","extensions","rejected","ceilings","searches","denied","excluded","rerouted")),
    ("Biif",("limited","trained","deferred","upper")),
)
FIELDS = [(key,fmt) for fmts,names in LAYOUT for key,fmt in zip(names,fmts,strict=True)]
SIZE = struct.calcsize("<"+"".join(t for k,t in FIELDS))
VISIBLE = ("target","operation","depth","departure","aim","delay","second","dash")
BRANCHES = ("live","duplicate","without_handoff")


def records(raw):
    if SIZE!=124 or len(raw)!=SIZE:
        raise ValueError("incorrect decision length")
    result={}
    offset=0
    for k,t in FIELDS:
        n=struct.calcsize("<"+t)
        word=raw[offset:offset+n]
        val=struct.unpack("<"+t,word)[0]
        if t=="B" and val not in (0,1):
            raise ValueError("noncanonical bool")
        if t=="f" and not math.isfinite(val) and not (k=="total" and val==math.inf):
            raise ValueError("nonfinite value")
        result[k]=(offset,val,word)
        offset+=n
    return result


def ulp(word):
    # Fold negative values around zero, but distinguish signed-zero bits
    # in the byte comparison. This measure is diagnostic, not a tolerance.
    value=struct.unpack("<I",word)[0]
    return -(value&0x7fffffff) if value&0x80000000 else value


def compare(expected, actual):
    a,b=records(expected),records(actual)
    z={}
    for k,t in FIELDS:
        i,x,u=a[k]
        j,y,v=b[k]
        if u==v:
            continue
        diff=dict(offset=i,left=u.hex(),right=v.hex())
        if t=="f" and math.isfinite(x) and math.isfinite(y):
            diff.update(absolute=abs(x-y),ulps=abs(ulp(u)-ulp(v)))
        z[k]=diff
    def action(q):
        return (q["valid"][1], *[q[k][2] for k in VISIBLE]) if q["valid"][1] else (0,q["depth"][2])
    return dict(exact=not z,fields=z,visible=action(a)==action(b),
                chosen=(a["valid"][1]==b["valid"][1] and (not a["valid"][1] or a["target"][1]==b["target"][1])),
                changed_bytes=sum(x!=y for x,y in zip(expected,actual,strict=True)))


def parse(text,n):
    lines=text.splitlines()
    if n<=0 or not lines or len(lines)!=n*3+1 or not lines[-1].startswith("origin "):
        raise ValueError("observations or trailer")
    rows=[]
    for i,line in enumerate(lines[:-1]):
        name,count,a,b=line.split("\t")
        if name!="comparison":
            raise ValueError("event")
        d=compare(base64.b64decode(a,validate=True),base64.b64decode(b,validate=True))
        if int(count)!=d["changed_bytes"]:
            raise ValueError("unstable comparison")
        rows.append(dict(case=i//3,branch=BRANCHES[i%3],**d))
    return rows


def overview(rows):
    totals=collections.Counter(k for r in rows for k in r["fields"])
    distances=[v["ulps"]for r in rows for v in r["fields"].values() if "ulps"in v]
    return dict(plans=len(rows),float_differences=len(distances),maximum_ulp=max(distances,default=None),
                exact=sum(r["exact"]for r in rows),different_first=sum(not r["chosen"] for r in rows),
                different_fields=sum(not r["visible"] for r in rows),counts=dict(totals))
