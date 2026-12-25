"""Account for time outside a measured update, including load pacing and reset duration.
Substage times nest inside the input-processing time; never add them twice.
"""
from engine_run import *
from time_review import Trace
from transition_review import intervals
from contact_review import proof
from collections import defaultdict,Counter
import csv,math,numpy as np

def describe(x):
    if len(x)==0:return None
    q=np.quantile(x,[.5,.95,.99,.999,1.])
    total=float(np.sum(x));k=max(1,math.ceil(len(x)*.01))
    return dict(median=q[0],p95=q[1],p99=q[2],p999=q[3],maximum=q[4],samples=len(x),seconds=total*1e-6,
                mean=total/len(x),fraction_top_one_percent=float(np.partition(x,len(x)-k)[-k:].sum()/total)if total else None)

def tick_cost(d,j):
    h=d/'slot01';t=Trace(h,j)
    must(t.layout['detail']and proof(h,j)['complete'],'meter')
    file=h/('transitions-%03d.tsv'%j)
    waits=intervals(file,t)
    flags=np.zeros(t.num,dtype='u1');delays=Counter();lengths=defaultdict(list)
    with file.open(encoding='utf-8-sig')as fp:
        for row in csv.DictReader(fp,delimiter='\t'):
            b=int(row['from']);end=int(row['until']);k=int(row['flags'])
            flags[b:end]=k;delays[k]+=int(row['wait'])/t.frequency;lengths[k].append(end-b)
    inclusive=t.end['wall']
    measured=float(t('total').sum()*1e-6)
    agent=float(t('agentTotal').sum()*1e-6)
    stages={k:describe(t(k))for k in 'agentTotal total core decide record observe refresh worldProps setup player scene evidence overhead endOverhead'.split()}
    rows=dict(agent=agent,after_input=measured-agent,pacing=waits['delay_s'],outside=inclusive-measured-waits['delay_s'])
    must(all(q>=-.001 for q in rows.values())and abs(sum(rows.values())-inclusive)<1e-4,'overlapping measurement')
    costs={str(k):dict(phase_ticks=int((flags==k).sum()),wait=delays[k],segments=len(series),
        length_min=min(series),length_max=max(series),length_median=float(np.median(series)),
        observed_agent_s=float(t('agentTotal')[flags==k].sum()*1.e-6))for k,series in lengths.items()}
    early=sorted(np.argsort(t('core'))[-8:],reverse=True)
    return dict(run=d.name,seq=j,inputs=t.num,duration=inclusive,reset=t.end['reset'],terminal=t.end['terminal'],
        scaled=float(t('delta').sum()),encounter=int((t('enemy')>0).sum()),clock_cost=rows,diagnostic=stages,flags=costs,
        slow_decisions=[dict(index=int(n),room=int(t('room')[n]),us=float(t('core')[n]),foes=int(t('enemy')[n]),objects=int(t('objects')[n]))for n in early],
        control_time=sha(h/('meter-%03d.f64'%j)))
def pooled(rows):
    n=sum(r['inputs']for r in rows);sec=sum(r['duration']for r in rows);total=Counter()
    for r in rows:total.update(r['clock_cost'])
    fixed=sum(v['wait']for r in rows for flag,v in r['flags'].items()if flag in ('2','3'))
    return dict(inputs=n,seconds=sec,costs=total,fraction={k:v/sec for k,v in total.items()},scaled=sum(r['scaled'] for r in rows),
       active=n/sec,encounter=sum(r['encounter'] for r in rows),wait_with_map_already_present=fixed,
       optimistic_ratio_only_if_work_identical=sec/(sec-fixed),
       nested_cost={name:sum(r['diagnostic'][name]['seconds']for r in rows)for name in rows[0]['diagnostic']})
def audit(protocol,output):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(protocol)+'.json')
    jobs=read(p)['jobs'];data={};totals=defaultdict(list)
    for q in jobs:
        d=e/'实验'/slug(q[0]);opts=read(d/'manifest.json')['options']
        safe=read(d/'safety.json');must(safe['no_clients']and not safe['faults']and safe['save_unchanged']and safe['original_binaries_unchanged'],'closed')
        group=opts['case']+'/'+opts['extra']['LAB_WAIT_FOR']
        must(opts['slots']==1 and opts['mode']=='auto'and opts['extra']['LAB_CLOCK']=='simulation','measurement boundary')
        rows=[tick_cost(d,j) for j in range(opts['repeats'])]
        totals[group].extend(rows)
        data[d.name]=rows
    result={k:pooled(v) for k,v in totals.items()}
    for k,v in result.items():print(k,v['inputs'],round(v['seconds'],2),{k:round(x,3)for k,x in v['fraction'].items()},round(v['optimistic_ratio_only_if_work_identical'],4))
    save(e/'核验'/(slug(output)+'.json'),dict(by_launch=data,summary=result,protocol=sha(p),code=sha(Path(__file__)),
        limits='Waiting with non-null map is not a guaranteed savings. Time from input to update end includes engine and other bridge work. Outside time includes batch overhead, unobserved intervals and synchronization.'))
if __name__=='__main__':audit(*sys.argv[1:3])
