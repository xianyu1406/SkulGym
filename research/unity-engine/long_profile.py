"""Account for the whole episode without attributing unsampled Unity work to a component.
Use already sealed logs, one at a time. No client launch, retry or sample filtering.
"""
from engine_run import *
from time_review import Trace
from collections import Counter,defaultdict
import numpy as np

PARTS=('observe','decide','record','agent_other','engine_window','outside_window')
SUBSETS=('refresh','threat','worldProps','core','setup','player','ledger')
def quant(x):
    p=np.quantile(x,[.5,.95,.99,.999])
    return dict(zip(('mean','p50','p95','p99','p999','max'),[float(z)for z in (x.mean(),*p,x.max())]))
def row(t):
    must(t.layout['detail'] and t.num>1,'instrumented')
    n=t.num;v=t('total');g=t('agentTotal');wall=t.end['wall']*1e6
    interval=np.diff(t('stamp'))*(1e6/t.frequency)
    gap=interval-v[:-1]
    must(len(interval)==n-1 and np.min(gap)>=-.00001 and np.min(v-g)>=-.00001,'overlapping timers')
    q={k:float(t(k).sum())for k in ('observe','decide','record',*SUBSETS)}
    q.update(agent_other=float(g.sum()-q['observe']-q['decide']-q['record']),engine_window=float((v-g).sum()),
             outside_window=float(wall-v.sum()))
    must(min(q.values())>=-.00001 and abs(sum(q[k]for k in PARTS)-wall)<.01,'nonoverlapping accounting')
    gc=np.diff(t('gc0'))>0;special=t('refresh')[:-1]>1.
    prior=(t('roomNext')[:-1]!=t('room')[:-1]);busy=t('enemy')[:-1]>0
    top=interval>=np.quantile(interval,.99)
    groups={}
    for name,mask in (('room_change',prior),('collection_count',gc),('enemy_visible',busy),
                      ('refresh_above_1us',special),('slowest_one_percent',top)):
        groups[name]=dict(n=int(mask.sum()),us=float(interval[mask].sum()),refresh_us=float(t('refresh')[:-1][mask].sum()),
                collect=int(gc[mask].sum()),outside_us=float(gap[mask].sum()),slow=int(top[mask].sum()))
    return dict(frames=n,wall_us=wall,sums=q,interval=quant(interval),groups=groups,
                timer=sha(t.slot/'meter-000.f64'),readings={k:quant(t(k))for k in SUBSETS})
def combine(rows):
    must(len(rows)>0,'nonempty')
    n=sum(q['frames']for q in rows);wall=sum(q['wall_us']for q in rows)
    by={};overlap=defaultdict(Counter)
    for k in (*PARTS,*SUBSETS):
        x=sum(z['sums'][k]for z in rows)
        by[k]=dict(micros=x/n,fraction=x/wall,ideal_speedup=wall/(wall-x))
    for r in rows:
        for k,q in r['groups'].items():overlap[k].update(q)
    return dict(episodes=len(rows),inputs=n,client_us=wall,us_per_input=wall/n,breakdown=by,groups=overlap,
       typical_interval={k:statistics.median(q['interval'][k]for q in rows)for k in rows[0]['interval']})
def audit(key,target):
    proc=psutil.Process()
    if os.name=='nt':proc.nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    e=envroot('SKUL_EVIDENCE');src=e/'核验'/slug(key)/'rotations.json';v=read(src)
    raw=[];totals={}
    for item in v['series']:
        for r in item['clock_health']['rows']:
            t=Trace(e/'实验'/slug(item['label'])/('slot%02d'%r['slot']),r['index'])
            z=row(t)
            must(z['timer']==r['readback'] and z['frames']==r['actual'],'historical source')
            raw.append(dict(z,identity=item['label'],width=item['clients'],slot=r['slot'],index=r['index']))
        if len(raw)%8==0:print('PROGRESS',len(raw),flush=True)
    must(sum(x['frames']for x in raw)==v['total']['results']['inputs'],'coverage')
    for n in sorted({r['width']for r in raw}):
        a=totals[n]=combine([x for x in raw if x['width']==n])
        print(n,a['inputs'],round(a['us_per_input'],1),{k:round(100*r['fraction'],3)for k,r in a['breakdown'].items()})
    save(e/'核验'/(slug(target)+'.json'),dict(rotations=sha(src),program=sha(Path(__file__)),by_width=totals,episodes=raw,
        additive=PARTS,subsets=SUBSETS,scope='Per-client active time, including client-side between-input delays. Overlap groups and subsegments are not additive. Outside the controller is not pure physics. The 1 us cutoff is descriptive. Zero-cost replacement is a ceiling on the measured subsegment only, not a forecast.'))
if __name__=='__main__':audit(*sys.argv[1:3])
