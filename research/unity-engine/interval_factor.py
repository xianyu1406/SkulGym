"""Summaries for real reference, unpaced, and selectively clocked openings.
Separate control speed, first crossing time, state changes and endpoint identity.
"""
from itertools import combinations
import math
from statistics import geometric_mean,median
from pathlib import Path
import sys
from engine_run import envroot,read,sha,slug,save,must

def first_cross(t):
    return t['data']['crossings'][0]['seconds'] if t['data']['crossings']else None
def metric(t):
    x=t['data'];v=t['measurement'];y=x['used']
    return dict(tick_rate=v['frames']/x['seconds'],inclusive=v['frames']/v['inclusive'],
        seconds_first=first_cross(t),control_first=x['crossings'][0]['tick']if x['crossings']else None,
        paused=y['paused'],in_calls=y['covered'],physical=x['physics'],step_seconds=x['game'],
        busy=v['cpu'],cpu_per_10k=v['cpu']*10000/v['frames'],end_to_end=v['inclusive'],observed=x['seconds'],
        peak=t['resources']['peak_private'],changes=x['changed'],uncovered_random=x['boundary_gaps'])
def differences(pairs,group):
    out=[]
    for a in pairs:
        if sorted(a['arms'])!=sorted(group):continue
        t=a['core']['groups']
        delta=dict(left=a['left'],right=a['right'],prefix=a['core']['common_prefix'],same=a['joint'],
             outcome=len(a['endpoint_differences']),world=t['world']['changes'],clock=t['clock']['changes'],
             keys=t['input']['changes'],random=a['random']['post']['changes'])
        out.append(delta)
    return out
def summarize(old,new):
    rows=old['rows']+new['rows'];a={}
    for key in ('reference','original','logical'):
        array=[metric(t) for t in rows if t['arm']==key]
        must(len(array)==2,'complete pair')
        a[key]=dict(trials=array,median={k:median([r[k]for r in array])if all(r[k]is not None for r in array)else None for k in array[0]})
    effects={}
    for k in ('tick_rate','inclusive','seconds_first','cpu_per_10k','control_first','physical','paused','in_calls'):
        x=[v[k]for v in a['original']['trials']];y=[v[k]for v in a['logical']['trials']]
        effects[k]=None if any(v is None or v<=0 for v in x+y)else geometric_mean(y)/geometric_mean(x)
    pairs=old['summary']['comparisons']+new['summary']['comparisons']
    must(len(pairs)==15 and len({(q['left'],q['right'])for q in pairs})==15,'all pairs')
    dist={}
    for i,j in combinations(['reference','original','logical'],2):
        dist[i+'_'+j]=differences(pairs,(i,j))
    for i in a:dist[i+'_self']=differences(pairs,(i,i))
    must(all(len(v)==(1 if k.endswith('self')else 4)for k,v in dist.items()),'all conditions')
    return dict(arms=a,factor=effects,traces=dist)

def report(tag,base,variant):
    root=envroot('SKUL_EVIDENCE');names=(base,variant)
    sources=[root/'核验'/(slug(k)+'_interval.json') for k in names]
    raw=[read(k)for k in sources];x,y=raw
    designs=[read(root/'work'/(k+'.json'))for k in names]
    must(x['technical']and y['technical']and x['program']==y['program']and x['code']==y['code']and x['extend'] and
         designs[1]['prior']==base and designs[1]['parameters']['approval']==sha(sources[0])and
         len({q['parameters']['stream']for q in designs})==1,'matched condition')
    for k,p,d in zip(names,raw,designs):
        must(p['source']==sha(root/'work'/(k+'.json'))and
             all(t['measurement']['frames']==d['allocation'][0]['frames']for t in p['rows']),'assignment')
    results=summarize(x,y)
    q=dict(program=sha(Path(__file__)),sources={k:sha(p)for k,p in zip(names,sources)},record=results,
           scope='Medians of two runs. Crossing and timing ratios are logical over original. All matches refer to observable state only, with shared samples and no approval for use in training.')
    dst=root/'核验'/(slug(tag)+'_factor.json')
    if dst.exists():must(read(dst)==q,'repeat')
    else:save(dst,q)
    for k,v in results['arms'].items():print(k,v['median'])
    print('ratio',results['factor'])
    for k,v in results['traces'].items():print(k,[(d['prefix'],d['outcome'],d['random'])for d in v])
if __name__=='__main__':report(*sys.argv[1:])
