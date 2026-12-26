"""Shared contract for provisioning time, native readiness, action work, and censored results."""
from __future__ import annotations
from collections import Counter
from pathlib import Path
from statistics import geometric_mean,mean
import json,sys,math

def ensure(x,why):
    if not x:raise ValueError(why)

def compare(records):
    seen=set();grouped={};cases=[]
    for k,runs in enumerate(records):
        ensure(len(runs)==(4 if k==0 else 8),'full block')
        effects=[];a=[]
        for j,r in enumerate(runs):
            ensure(r['case']==k and r['order']==j and r['evidence']not in seen and
                   r['mode']==('passive' if k==0 or j in (0,3,5,6)else 'normal'),'order')
            seen.add(r['evidence'])
            ensure(r['inputs']==r['callbacks']==r['observed']==1600 and r['alerts']==r['page']==0,'exposure')
            ensure(0<r['registration']<=r['wall'] and 0<r['active']<=r['wall'] and
                r['p99']>0 and r['peak']>0,'observed time')
            for m in ('seed','reseed','load','entered','first'):
                ensure(len(r[m])==64,'missing witness')
            ensure(r['seed']==r['reseed'],'different declared seed')
            w=r['waits']
            ensure(len(w)>0 and all(0<=x['first']<x['beyond']<=r['inputs'] and x['elapsed']>0 and
                 x['all_loading']and x['all_frozen'] and not x['right_censored'] and
                 x['beyond']-x['first']==x['frames']for x in w),'scope')
            ensure(all(x['beyond']<=y['first']for x,y in zip(w,w[1:])),'overlap')
            ensure(r['changes']==r['restores']==(len(w)if r['mode']=='normal'else 0),'interventions')
            missing=sum(x['elapsed']for x in w)
            ensure(0<missing<=r['active'],'clock bounds')
            a.append(dict(missing_ratio=missing,active_ratio=r['active'],peak_ratio=r['peak'],p99_ratio=r['p99']))
        count={t:len({v[t]for v in runs})for t in ('seed','reseed','load','entered','first')}
        if k:
            for j in range(0,8,2):
                u,v=(j,j+1)if runs[j]['mode']=='passive'else(j+1,j)
                ensure(runs[u]['rooms']==runs[v]['rooms']and len(runs[u]['waits'])==len(runs[v]['waits']),'endpoint mismatch')
                effects.append({m:a[v][m]/a[u][m]for m in a[v]})
        values={field:geometric_mean(row[field]for row in effects)for field in a[0]}if effects else {}
        cases.append(dict(contrasts=effects,effects=values,distinct_states=count,
            less_time_waiting=sum(c['missing_ratio']<1 for c in effects),
            less_time_active=sum(c['active_ratio']<1 for c in effects),
            reinterpretable_speed=bool(effects and all(r['complete_equivalence']is True for r in runs))))
    ensure(len(records)==3,'three allocations')
    return dict(studies=cases,sessions=len(seen),frames=sum(q['inputs']for r in records for q in r))

def export(path):
    from engine_run import envroot,read,save,sha
    e=envroot('SKUL_EVIDENCE');sources=[];parts=[];expect=[]
    for i,label in enumerate(('map_observe26','map_normal26','map_other26')):
        f=e/'核验'/(label+'_review.json');s=read(f);sources.append(sha(f))
        ensure(s['protocol']==sha(e/'work'/(label+'.json'))and s['coverage'],'study')
        equivalent=all(d['core']['equivalent']for d in s['pairs']);trials=[]
        for j,item in enumerate(s['rows']):
            v=item['trace'];r=item['measure'];h=e/'实验'/item['label']/'slot01'
            ensure(sha(h/'scene-delivery.bin')==v['identity'] and sha(h/'meter-000.f64')==item['prefix']['meter'],'binding')
            marks={r['kind']:r['state'] for r in v['reset_events']if r['step']==0}
            trials.append(dict(order=j,case=i,mode=item['arm'],observed=v['n'],registration=v['reset_seconds'],evidence=v['identity'],
              active=r['active'],wall=r['inclusive'],peak=r['peak'],p99=v['gap_p99_us'],waits=v['loads'],rooms=item['prefix']['room_numbers'],
              inputs=r['inputs'],callbacks=r['callbacks'],alerts=r['alarms'],page=r['page_growth'],changes=v['writes'],
              restores=sum(q['kind']==11 for q in v['reset_events']),complete_equivalence=equivalent,
              seed=marks[1],reseed=marks[2],load=marks[4],entered=marks[6],first=v['first_state']))
        parts.append(trials);expect.append(s.get('ratios',{}))
    summary=compare(parts)
    ensure([d['effects']for d in summary['studies']]==expect,'independent reconstruction')
    save(path,dict(schema='scene-costs/1',studies=parts,summary=summary,sources=sources,
         scope='Two separate historical action sequences, same castle start. Loader priority on a frozen missing-map interval only. Identical input is insufficient to rank different trajectories.'))
    print('VERIFIED',summary['sessions'],summary['frames'])

if __name__=='__main__':
    if sys.argv[1]=='build':export(Path(sys.argv[2]))
    else:
        q=json.loads(Path(sys.argv[1]).read_bytes())
        ensure(q['schema']=='scene-costs/1' and compare(q['studies'])==q['summary'],'export changed')
        for r in q['summary']['studies']:print(r['distinct_states'],r['effects'],r['reinterpretable_speed'])
