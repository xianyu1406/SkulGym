"""Compare reserve headroom to active pressure, never lower limits based on this report."""
from __future__ import annotations
import csv,math,statistics,sys
from collections import defaultdict,Counter
from engine_run import read,save,sha,envroot,slug,must,stamp,Path

def quantiles(v):
    if not v:return None
    y=sorted(v);n=len(y)
    return dict(n=n,minimum=min(v),p50=statistics.median(y),p95=y[math.ceil(.95*n)-1],
                p99=y[math.ceil(.99*n)-1],maximum=max(v))

def replay(rows):
    classes=defaultdict(list)
    for a in rows:
        if not int(a['admissions']):continue
        count=int(a['admissions'])
        classes['any'].append(a)
        if a['status']not in ('completed','gated','native','scratch'):classes['interrupted'].append(a);continue
        if count!=1:classes['measured_pair'].append(a);continue
        if a['mode']=='auto'and int(a['frames'])>120000:classes['reused_session'].append(a)
        if a['mode']=='full'and int(a['frames'])<=7680:classes['short_tapes'].append(a)
        if a['tag'].startswith('fresh_main01_'):classes['held_'+a['tag'][-2]].append(a)
        if a['mode']=='auto'and a['build']=='stock':classes['stock_auto'].append(a)
    groups={}
    for k,items in classes.items():
        recorded=[t for t in items if int(t['memory_samples'])]
        fields=['peak_private','concurrent_obs','page_used','page_increase','gpu_used','physical_free','virtual_available','system_disk']
        groups[k]=dict(observed=len(recorded),attempts=len(items),controls=sum(int(r['frames'])for r in items),
          flagged=sum(bool(t['pressure'])for t in items),alarms=sum(int(t['alerts'])>0 for t in items),
          counters={f:quantiles([float(v[f])for v in recorded if v[f]])for f in fields})
    return groups
def capacity(facts,slots,limits):
    n=slots*limits['instance']
    commit=max(limits['commit'],math.ceil(.09*facts['limit']))+n
    return dict(physical=facts['free']-limits['ram']-n,commit=facts['available']-commit,
          system_disk=facts['system_disk']-limits['sys_disk'],
          gpu=facts['gpu_free']-limits['gpu']-slots*limits['device_start'],
          data=min(facts['storage'].values())-limits['data_disk'])
def readings(samples,floor):
    count=0;results={}
    for slots in range(1,6):
        series=[capacity(v['facts'],slots,floor)for v in samples]
        blocked=Counter()
        for row in series:
            blocked.update(k for k,v in row.items()if v<0)
        results[slots]=dict(n=len(series),eligible=sum(s['eligible']>=slots for s in samples),
           bottlenecks=blocked,margins={k:quantiles([v[k]for v in series])for k in series[0]})
    return results

def main(cut,out,surveys):
    e=envroot('SKUL_EVIDENCE');root=e/'成本'/slug(cut)
    meta=read(root/'summary.json')
    must(meta['table']==sha(root/'attempts.csv'),'ledger')
    with (root/'attempts.csv').open(encoding='utf-8-sig')as f:
        rows=list(csv.DictReader(f))
    must(len(rows)==meta['closed'] and sum(int(v['admissions'])for v in rows)==meta['admitted'],'row count')
    report=replay(rows);host={}
    from resources import Guard
    from dataclasses import asdict
    floor=asdict(Guard())
    guard=sha(Path(__file__).with_name('resources.py'))
    for tag in surveys:
        file=e/'核验'/(slug(tag)+'.json')
        panel=read(file);must(panel['guard']==guard,'limits changed')
        host[tag]=dict(projection=readings(panel['readings'],floor),source=sha(file))
    save(e/'核验'/(slug(out)+'.json'),dict(utc=stamp(),code=sha(Path(__file__)),conditions=guard,limits=floor,observations=host,
          historical=report,reference=sha(root/'attempts.csv'),scope='Windows host observations only. Groups can overlap. Idle headroom counts are not validated throughput or admission. Resource ceilings stay intact.'))
    for k,g in report.items():
        z=g['counters']['peak_private']
        print(k,g['attempts'],round(z['p50'],1),round(z['p99'],1),round(z['maximum'],1),g['flagged'])
    for k,g in host.items():
        print(k,[(a,q['eligible'],q['bottlenecks'])for a,q in g['projection'].items()][:3])
if __name__=='__main__':main(sys.argv[1],sys.argv[2],sys.argv[3:])
