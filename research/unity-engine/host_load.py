"""Independent reading of co-active CPU interference and short control prefixes.

System utilization may be cached and is not an attribution to other processes.
Do not drop or rank episodes by these diagnostics.
"""
import json
import sys
from pathlib import Path

import numpy as np
from actor_review import load_actor
from engine_run import envroot,must,read,save,sha,slug

def cpu_proxy(records,width,threads):
    seconds=busy=clients=0.
    gaps=negative=used=0
    peak=0
    for a,b in zip(records,records[1:]):
        x=a['processes'];y=b['processes']
        if len(x)!=width or x.keys()!=y.keys() or any(x[k]['pid']!=y[k]['pid']or
             '/' not in x[k]['phase']or '/' not in y[k]['phase'] for k in x):
            gaps+=1
            continue
        elapsed=b['sample_interval']
        total=elapsed*threads
        count=sum(y[k]['cpu']-x[k]['cpu'] for k in x)
        must(0<elapsed<=2 and 0<=b['cpu']<=100 and count>=-.00001,'sample')
        seconds+=elapsed;clients+=count;busy+=total*b['cpu']/100
        peak=max(peak,elapsed)
        negative+=count>total*b['cpu']/100
        used+=1
    must(seconds>0,'coexisting clients')
    return dict(included=used,excluded=gaps,negative=negative,seconds=seconds,longest=peak,
       system=busy*100/(threads*seconds),client=clients*100/(threads*seconds),
       residual=(busy-clients)*100/(threads*seconds),core_equivalents=(busy-clients)/seconds)

def prefix(m,h,labels,n=1800):
    must(len(m['before'])>=n and not np.any(m['room'][:n]!=m['room'][0]) and
         np.all(m['roomAfter'][:n]==m['room'][0]),'constant first room')
    dt=np.diff(np.r_[0,m['end'][:n]])*1e6/h
    fields='requested held pressed released sampled room x y footX footY hp maxHp shield damage taken kills bosses gold bones enemyCount cleared blocked dialogue interacting hasDash invulnerable dashCd scale fixedDt step_dt globalDt'.split()
    p={k:m[k][:n].copy()for k in fields}
    for k in ('skull','second','map'):
        p[k]=np.asarray([labels[int(i)]for i in m[k][:n]])
    p['physics']=m['fixedAfter'][:n]-m['fixed'][:n]
    return p,dt

def compare(a,b):
    x,t=a;y,u=b
    must(x.keys()==y.keys() and len(t)==len(u),'common keys')
    n=len(t);first=n;fields=[]
    for k in x:
        v=np.flatnonzero(x[k]!=y[k])
        if len(v) and v[0]<=first:
            if v[0]<first:first=int(v[0]);fields=[]
            fields.append(k)
    def median(v):return float(np.median(v)) if len(v) else None
    return dict(n=n,matched=first,first=fields,ref_median=median(t),median=median(u),
        matched_reference=median(t[:first]),matched_median=median(u[:first]))

def analyze(output,labels):
    e=envroot('SKUL_EVIDENCE');destination=e/'核验'/(slug(output)+'_load.json')
    must(len(labels)==len(set(labels))and labels,'unique')
    rows=[];first={}
    for key in labels:
        p=e/'核验'/(slug(key)+'_rooms.json');q=read(p);c=q['case']
        parent=e/'实验'/(key+'_clients')
        safe=read(parent/'safety.json');file=parent/'resources.jsonl'
        enroll=e/'work'/(key+'.json')
        must(q['enrollment']==sha(enroll) and q['qualified'] and q['summary']['all_confirmed']and
           safe['resources']==sha(file) and not safe['faults'],'checked process')
        occupancy=cpu_proxy(list(map(json.loads,file.read_bytes().splitlines())),q['width'],len(read(enroll)['topology']['allowed']))
        lanes=[]
        for row in q['lanes']:
            folder=parent/('slot%02d'%row['slot'])
            must(row['meter']==sha(folder/'actor.f64'),'timers')
            m,h,_,names=load_actor(folder)
            v=prefix(m,h,names)
            if c not in first:
                must(q['width']==1,'reference first')
                first[c]=v
            sim=compare(first[c],v)
            lanes.append(dict(slot=row['slot'],prefix=sim,labels=sha(folder/'actor.labels'),columns=sha(folder/'actor.columns')))
        print(key,'load',[round(occupancy[k],2)for k in ('system','client','residual','core_equivalents')],
              'prefix',[(r['prefix']['matched'],round(r['prefix']['median']))for r in lanes])
        rows.append(dict(key=key,source=sha(p),case=c,width=q['width'],occupancy=occupancy,lanes=lanes))
    record=dict(code=sha(Path(__file__)),rows=rows,scope='Co-active coverage based on last room status. Cached system CPU minus measured client CPU, not an attribution. Prefix comparison uses selected observable state, relative physics steps and bound buttons only.')
    if destination.exists():must(read(destination)==record,'repeat')
    else:save(destination,record)
if __name__=='__main__':analyze(sys.argv[1],sys.argv[2:])
