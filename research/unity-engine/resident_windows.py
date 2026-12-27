"""Tie private high-water changes to bounded windows of observed engine time.

An interval can include multiple loads, allocations or GC cycles. Never add
overlapping runtime counters or infer that all its time was a GC pause.
"""
from __future__ import annotations
from pathlib import Path
import hashlib,json,math,statistics,argparse
from collections import Counter,defaultdict
from itertools import pairwise

MIB=1<<20

def digest(f):
    with Path(f).open('rb')as g:return hashlib.file_digest(g,'sha256').hexdigest()

def loss(prev,cur):
    """Return the peak increment and its portion absent at both samples."""
    if prev['high']>cur['high'] or any(z['private']>z['high']for z in (prev,cur)):
        raise ValueError("counter time order")
    return cur["high"]-prev["high"],max(0,cur["high"]-max(prev["high"],prev["private"],cur["private"]))

def summarize(windows,seconds):
    count=sum(q['n']for q in windows)
    total=sum(q["seconds"] for q in windows)
    stats=dict(windows=len(windows),n=count,seconds=total,fraction=total/seconds if seconds>0 else None,
            collections=sum(q["collections"] for q in windows),high_mib=sum(q['new'] for q in windows)/MIB,
            unseen_mib=sum(q['hidden'] for q in windows)/MIB,
            peak_events=sum(q['new']>0 for q in windows),longest_ms=max((q['longest_ms']for q in windows),default=None))
    if count:
        stats['us_per_control']=1e6*total/count
        stats['components_s']={k:sum(q['components_s'][k] for q in windows)for k in windows[0]['components_s']}
    return stats

def aggregate(obs):
    if not obs or obs[0]['a']!=0 or any(x['b']!=y['a']for x,y in pairwise(obs)):
        raise ValueError("gaps")
    result={};total=sum(x["seconds"]for x in obs)
    for name,sel in [('all',obs),('loading',[x for x in obs if x['loading']]),
                     ('not_loading',[x for x in obs if not x['loading']])]:
        result[name]=summarize(sel,total)
        for key,mode in [('gc',True),('no_gc',False)]:
            result[name+'_'+key]=summarize([x for x in sel if bool(x['collections'])==mode],total)
    return result

def examine(a,hz,labels,records):
    import numpy as np
    n=len(a['tick'])
    if records[0]['tick']!=0 or records[-1]['tick']!=n:raise ValueError("boundary")
    walls=np.diff(np.r_[0,a['end']])/hz
    if np.any(walls<0)or hz<=0:raise ValueError("timing")
    reading=a['reading']/hz;planning=a['planning']/hz;journal=a['journal']/hz
    other=(a['work']-a['reading']-a['planning']-a['journal'])/hz
    gap=(a['before']-np.r_[0,a['end'][:-1]])/hz
    if np.min(other)<0 or np.min(gap)<0:raise ValueError("component overlap")
    parts=dict(read=reading,decide=planning,journal=journal,other_work=other,between=gap)
    if not np.allclose(sum(parts.values()),walls,atol=1e-7,rtol=0):raise ValueError("partition")
    maps=a['map']
    changed=(a['room']!=a['roomAfter'])|(maps==0)
    # Attribute a token switch at t to the boundary t-1 -> t.
    changed[:-1]|=maps[1:]!=maps[:-1]
    windows=[]
    for v,w in pairwise(records):
        i=v['tick'];j=w['tick']
        if j<=i or w['gc']<v['gc']:raise ValueError("sample order")
        sample=slice(i,j);new,hidden=loss(v,w)
        k=i+int(np.argmax(walls[sample]))
        windows.append(dict(a=i,b=j,n=j-i,room_before=v['room'],room_after=w['room'],
           map_before=labels[maps[i]],map_after=labels[maps[min(j,n-1)]],
           loading=bool(np.any(changed[sample])or v['room']!=w['room']),
           loading_controls=int(changed[sample].sum()),collections=int(w['gc']-v['gc']),new=new,hidden=hidden,
           first_private=v['private']/MIB,last_private=w['private']/MIB,high_mib=w['high']/MIB,
           deltas={k:(w[k]-v[k])/MIB for k in ('managed','used','allocated','reserved','unused')},
           seconds=float(walls[sample].sum()),components_s={k:float(t[sample].sum()) for k,t in parts.items()},
           longest_at=k,longest_ms=float(1000*walls[k])))
    result=aggregate(windows);stats=result['all']
    if abs(stats['seconds']-a['end'][-1]/hz)>1e-5 or stats['n']!=n:raise ValueError("time total")
    if stats['high_mib']!=(records[-1]['high']-records[0]['high'])/MIB:raise ValueError("peak total")
    return dict(groups=result,largest=sorted(windows,key=lambda q:-q["new"])[:8],
       longest=sorted(windows,key=lambda q:-q["longest_ms"])[:5],
       active_peak=records[-1]['high']/MIB,highest_current=max(t['private']for t in records)/MIB,
       managed_at_end=records[-1]['managed']/MIB,managed_start=records[0]['managed']/MIB,
       reserved_start=records[0]['reserved']/MIB,reserved_end=records[-1]['reserved']/MIB,
       private_start=records[0]['private']/MIB,private_end=records[-1]['private']/MIB,
       marker_steps=int(changed.sum()),marker_seconds=float(walls[changed].sum()),
       census={k:float(r.sum())for k,r in parts.items()})

def study(root,tag):
    from actor_review import load_actor
    from resident_probe import parse
    spec=root/'work'/(tag+'.json')
    validated=root/'核验'/(tag+'_resident.json')
    report=json.loads(validated.read_bytes())
    design=json.loads(spec.read_bytes())
    if not report['technical']or report['source']!=digest(spec)or report['program']!=design['program']:
        raise ValueError("unverified observations")
    cohorts=[]
    if len(report['rows'])!=len(design['allocation']):raise ValueError('allocation')
    for rec,v in zip(report['rows'],design['allocation']):
        code=v['label'];p=root/'实验'/code/'slot01';data=rec['data'];actor=load_actor(p)
        if code!=rec['label']or digest(p/'resident.bin')!=data['source']:raise ValueError('memory binding')
        a,hz,_,labels=actor
        records=parse((p/'resident.bin').read_bytes(),a,hz)
        if len(a['tick'])!=rec['measurement']['frames']:raise ValueError('coverage')
        out=examine(a,hz,labels,records)
        media={name:digest(p/name)for name in ['resident.bin','actor.columns','actor.f64','actor.labels','actions.bin']}
        obs=rec['measurement']
        cohorts.append(dict(**out,files=media,label=code,case=v['case'],terminal=obs['terminal'],
           cpu=obs['cpu'],inclusive=obs['inclusive'],hz=obs['rate'],p99_us=obs['p99'],
           resources=rec['resources'],external_agreement=data['agreement'],absent=data['monitor']['missing']))
    return dict(method=digest(Path(__file__)),design=digest(spec),review=digest(validated),rows=cohorts,
          scope="Measured phase association only. Other work includes any uninstrumented adapter and engine activity.")
if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path);parser.add_argument('tag');parser.add_argument('out',type=Path)
    a=parser.parse_args()
    if not a.tag.isascii()or not a.tag.replace('_','').isalnum():parser.error("tag")
    result=study(a.root,a.tag)
    with a.out.open('x',encoding="utf8")as f:json.dump(result,f,indent=1,sort_keys=True,allow_nan=False)
    for r in result['rows']:
        t=r['groups']
        print(r['label'],r['terminal'],t['all']['n'],*[round(n,2)for n in [r['active_peak'],r['highest_current'],
            t['all']['high_mib'],t['loading']['high_mib'],t['all']['unseen_mib'],t['loading']['unseen_mib']]])
