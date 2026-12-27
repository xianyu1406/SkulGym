"""Separate local object handles, observable facts, and first physical differences.

This script never replaces an existing exact comparison. Same observed content
is narrower than object identity. Unsampled or ambiguous rows remain unknown.
"""
from collections import Counter
from pathlib import Path
import argparse,gzip,hashlib,itertools,json,math
import numpy as np
from actor_review import load_actor
from actor_pairs import COLUMNS,compare

def digest(p):
    with p.open("rb")as f:return hashlib.file_digest(f,"sha256").hexdigest()

def earliest(flags):
    indices=np.flatnonzero(flags)
    return dict(n=int(indices.size),first=int(indices[0])if indices.size else None)

def observe(v):
    if v is None:return None
    ident=v["interacting"]
    if not ident:return ()
    candidates=[k for k,t in enumerate(v["objectIds"])if t==ident]
    if len(candidates)!=1:return None
    i=candidates[0]
    if any(len(v[k])<=i for k in ("objectNames","stock","prices","currency")):return None
    row=v["objects"][6*i:6*i+6]
    if len(row)!=6:return None
    pos=(v["x"]+row[0],v["y"]+row[1])
    if not all(math.isfinite(x)for x in pos):return None
    return (v['map'],v['room'],v['objectNames'][i],v['stock'][i],v['prices'][i],v['currency'][i],*row[2:],*pos)

def classify(left,right,tolerance=.005):
    a=observe(left);b=observe(right)
    if a is None or b is None:return "unresolved"
    if not a or not b:return "absent_both" if a==b else "one_absent"
    if a[:-2]!=b[:-2]:return "content_or_state"
    if math.dist(a[-2:],b[-2:])>tolerance:return "location"
    return "same_observation"

def counter(data,names):
    return np.vstack([data[k]for k in names])

def inspect(folder):
    f=folder/"states.jsonl.gz"
    with gzip.open(f,"rb")as g:
        states={}
        for v in map(json.loads,g):
            i=v['frame']
            if i in states:raise ValueError("multiple states on one frame")
            states[i]=v
    series=load_actor(folder)
    a=series[0]
    assert all(i==int(a['tick'][i])and v['interacting']==int(a['interacting'][i])for i,v in states.items())
    return series,states,{p:digest(folder/p)for p in ["actor.f64","actor.labels","actor.columns","states.jsonl.gz","actions.bin"]}

def analyze(left,right):
    (a,_,_,na),sa,_=left;(b,_,_,nb),sb,_=right
    assert len(a['tick'])==len(b['tick']) and np.array_equal(a['tick'],b['tick'])
    full=compare(left[0],right[0])
    handle=a['interacting']!=b['interacting']
    other=tuple(n for n in COLUMNS['world']if n!='interacting')
    world=np.any(counter(a,other)!=counter(b,other),axis=0)
    position=np.hypot(a['footX']-b['footX'],a['footY']-b['footY'])
    def subset(flags):
        counts=Counter();first={}
        for v in np.flatnonzero(flags):
            i=int(v);k=classify(sa.get(i),sb.get(i));counts[k]+=1
            if k not in first:first[k]=i
        if sum(counts.values())!=int(np.count_nonzero(flags)):raise ValueError("coverage")
        return dict(groups=dict(counts),first=first)
    details={}
    for k in COLUMNS['world']:
        v=earliest(a[k]!=b[k])
        if v['n']:details[k]=v
    return dict(core=full['core'],by_field=details,input=full['groups']['input'],state_except_focus=earliest(world),
                focus_diff=subset(handle),only_focus_within_world=subset(handle&~world),
                displacement={str(x):earliest(position>x) for x in (0,.01,.25,1.)},
                max_position=float(np.max(position)),first_reason=full['groups']['why']['first'])

def study(root,tag):
    base=root/'核验'/(tag+'_reuse.json')
    original=json.loads(base.read_bytes());assert original['technical']
    runs={};sets=[]
    for row in original["rows"]:
        name=row["label"]
        if not name.replace('_','').isalnum()or not name.isascii():raise ValueError("name")
        data=inspect(root/'实验'/name/'slot01')
        assert len(data[0][0]["tick"])==row["measurement"]["frames"]
        runs[name]=data
    for pair in original["summary"]["comparisons"]:
        x,y=pair["a"],pair["b"];left,right=runs[x],runs[y]
        report=analyze(left,right)
        assert report['core']==pair['states']['core'] and report['input']==pair['states']['groups']['input']
        sets.append(dict(a=x,b=y,arms=pair['arms'],result=report))
    assert len(sets)==len(runs)*(len(runs)-1)//2
    # Select an explanatory row by the earliest common observed handle
    # discrepancy between the two transfer conditions, not by the outcome.
    focus=set()
    for item in sets:
        if set(item['arms'])!={'map','reference'}:continue
        slot=item['result']['by_field'].get('interacting',{}).get('first')
        if slot is not None:focus.add(slot)
    examples=[]
    for t in sorted(focus)[:3]:
        for name,(fields,states,_) in runs.items():
            obs=observe(states.get(t))
            examples.append(dict(name=name,tick=t,handle=int(fields[0]['interacting'][t]),
              observation=obs,first_seen=next((q for q,z in states.items()if obs and obs[3]in z['stock']and obs[2]in z['objectNames']),None)))
    return dict(evidence=digest(base),analysis=digest(Path(__file__)),sources={k:r[2]for k,r in runs.items()},
                pairs=sets,examples=examples,scope='Cross-process labels may differ. A matching sample cannot certify identity or repair RNG alignment.')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('tag');parser.add_argument('output',type=Path)
    args=parser.parse_args()
    if not args.tag.replace('_','').isalnum() or not args.tag.isascii():parser.error("tag")
    report=study(args.root,args.tag)
    with args.output.open('x',encoding='utf8')as f:json.dump(report,f,ensure_ascii=False,allow_nan=False,indent=1,sort_keys=True)
    print(len(report['pairs']),len(report['examples']))
