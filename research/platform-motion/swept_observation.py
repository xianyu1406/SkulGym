"""Test whether control-boundary samples bracket a potential geometric contact.

No step of this diagnostic changes an input. A bracketing segment is an
analytical assumption; it is not an engine event.
"""
from collections import Counter
import math
from threat_stream import bits,require
from joint_evidence import distribution


def rectangle(body):
    return (body["x0"]-body["width"],body["y0"],body["x0"]+body["width"],body["y0"]+body["height"])


def gaps(a,b):
    return b[0]-a[2],a[0]-b[2],b[1]-a[3],a[1]-b[3]


def distance(a,b):
    x,y,u,v=gaps(a,b)
    return math.hypot(max(0,x,y),max(0,u,v))


def contact(a0,a1,b0,b1):
    """For each dimension require both non-separation inequalities simultaneously."""
    for box in (a0,a1,b0,b1):
        require(len(box)==4 and all(math.isfinite(p)for p in box)and box[0]<=box[2]and box[1]<=box[3],"invalid box")
    start,end=0.,1.
    for x,y in zip(gaps(a0,b0),gaps(a1,b1)):
        if x>0 and y>0:return None
        if x>0:start=max(start,x/(x-y))
        if y>0:end=min(end,-x/(y-x))
    return (start,end)if start<=end else None


def single(a,b,r0,r1):
    u,v=r0[6],r0[7]
    left=r0[2:6];right=r1[2:6];front=tuple(x+(u if i%2==0 else v)for i,x in enumerate(left))
    dx=(right[0]+right[2]-left[0]-left[2])*.5
    dy=(right[1]+right[3]-left[1]-left[3])*.5
    separation=math.hypot(dx,dy)
    lead=contact(a,b,left,right)
    initial=bool(r0[-1]);last=bool(r1[-1]);start=distance(a,left);end=distance(b,right)
    return dict(id=r0[0],active=initial,following=last,exhausted=initial and not last,
      old_gap=start,new_gap=end,initial_touch=initial and start==0,last_touch=last and end==0,
      shift=separation,teleport=separation>4.,residual=math.hypot(dx-u,dy-v),
      bracket=list(lead)if lead else None,swept=lead is not None,
      left=initial and lead is not None,right=last and lead is not None,both=initial and last and lead is not None,
      ending=initial and not last and lead is not None,
      predicted=initial and contact(a,a,left,front)is not None,
      future_body=initial and contact(a,b,left,front)is not None,
      unfiltered=contact(a,a,left,front)is not None)


def compare_pair(a,b):
    if a["t"]+1!=b["t"]or a["room"]!=b["room"]:return [],"different"
    if a["sampled"]!=262143 or b["sampled"]!=262143 or b["held"]!=a["key"]:return [],"input"
    if not bits(a,"valid")or not bits(b,"valid"):return [],"not_controlled"
    if a["source"]==0 or b["source"]!=a["source"]:return [],"source_gap"
    old={k[0]:k for k in a["box"]};new={k[0]:k for k in b["box"]}
    if not old or not new:return [],"absent"
    first=rectangle(a);second=rectangle(b)
    pairs=[single(first,second,old[k],new[k])for k in old.keys()&new.keys()]
    return pairs,"same"if old.keys()==new.keys()else "partial"


def flags(boxes):
    options="initial_touch last_touch swept left right both ending predicted future_body unfiltered active following exhausted teleport".split()
    return {key:any(p[key]for p in boxes)for key in options}


def collect(label,rows,events):
    tags={r["t"]:r for r in events if r["readable"]}
    all_injury={r["t"]for r in events}
    matched=[];positive=[];used=set()
    for a,b in zip(rows,rows[1:]):
        k=b["t"]
        if not a["box"]and k not in tags:continue
        pairs,reason=compare_pair(a,b)
        if k in tags:
            used.add(k)
            if a["source"]!=tags[k]["owner"]:
                pairs=[];reason="owner_not_visible"
        stable=[p for p in pairs if not p["teleport"]]
        summary=dict(tag=label,t=k,phase=reason,hit=k in tags,any_hit=k in all_injury,
                     exposed=not bits(a,"evading")and not bits(a,"invulnerable"),
                     overlap=flags(pairs),continuous=flags(stable),n=len(pairs),stable_n=len(stable))
        if pairs:matched.append(summary)
        if k in tags:
            positive.append(dict(summary,event=tags[k],measurements=pairs))
    for k in tags.keys()-used:positive.append(dict(tag=label,t=k,phase="last",hit=True,n=0,stable_n=0,event=tags[k],measurements=[]))
    require(len(positive)==len(tags),"preserve all injuries")
    return dict(samples=matched,events=positive)


def counts(rows):
    total=Counter();by_type={}
    for q in rows:
        total["n"]+=1
        total["hit"]+=int(q["hit"])
        total["other_hurt"]+=int(not q["hit"]and q["any_hit"])
        for key,val in q["rule"].items():
            if key not in by_type:by_type[key]=Counter()
            by_type[key]["match"if q["hit"]else "unlinked"]+=int(val)
            by_type[key]["missed"]+=int(not val and q["hit"])
    return dict(rows=dict(total),channels={k:dict(v)for k,v in by_type.items()})


def summarize(inputs):
    positives=[d for z in inputs for d in z["events"]]
    linked=[y for x in positives for y in x["measurements"] if y["active"] or y["following"]]
    classes=dict(Counter(q["phase"]for q in positives))
    roster={}
    for static in (False,True):
        for clean in (False,True):
            rows=[]
            for query in inputs:
                for a in query["samples"]:
                    if (clean and not a["exposed"])or(static and not a["stable_n"]):continue
                    rows.append(dict(a,rule=a["continuous"if static else "overlap"]))
            roster[("stable"if static else "all")+("_unprotected" if clean else "")]=counts(rows)
    return dict(n=len(positives),visibility=classes,measured=len(linked),series=roster,
                movement_error=distribution([q["residual"]for q in linked]),
                prior_separation=distribution([q["old_gap"]for q in linked]),
                after_separation=distribution([q["new_gap"]for q in linked]))
