"""Matched, order-balanced diagnostics. Do not infer population effects from repeated tapes."""
from __future__ import annotations
from collections import Counter
from itertools import permutations
from statistics import geometric_mean, median
import json, sys, math
from pathlib import Path

MEASURES = ('hz', 'inclusive', 'cpu', 'peak', 'group', 'mono', 'p95', 'p99', 'mean')
UNITS = dict(hz='frames/s', inclusive='frames/s incl. startup and exit', cpu='process s/10000 frames',
             peak='MiB/process', group='MiB/simultaneous', mono='MiB', p95='us', p99='us', mean='us')

def ensure(condition, message):
    if not condition:
        raise ValueError(message)

def stats(values):
    return dict(mean_ratio=geometric_mean(values), median=median(values),
                minimum=min(values), maximum=max(values), above=sum(v>1 for v in values),
                below=sum(v<1 for v in values), equal=sum(v==1 for v in values))

def check(rows):
    ensure(len(rows)==18, 'expected six complete three-treatment blocks')
    tracks = {}
    seen = set()
    orders = []
    batches = []
    for b in range(6):
        items = rows[3*b:3*b+3]
        keys = tuple(r['arm'] for r in items)
        ensure(set(keys)==set(range(3)) and all(type(x)is int for x in keys), 'arm mismatch')
        orders.append(keys)
        names = {r['case'] for r in items}
        ensure(len(names)==1, 'different workloads in one block')
        name = names.pop()
        tracks.setdefault(name, []).append(b)
        for r in items:
            ensure(r['agreement']is True and r['id'] not in seen, 'ineligible or repeated entry')
            seen.add(r['id'])
            ensure(type(r['frames'])is int and r['frames']==r['callbacks'] and r['frames']>0, 'loss')
            ensure(all(type(r[k])in (float,int) and math.isfinite(r[k])and r[k]>0 for k in MEASURES), 'invalid measurement')
            ensure(r['p95']<=r['p99'], 'quantile order')
            ensure(r['inclusive']<=r['hz']*(1+1e-8), 'clock identity')
        batches.append({r['arm']:r for r in items})
    ensure(set(orders)==set(permutations(range(3))), 'unbalanced triplets')
    ensure(len(tracks)==2, 'two workloads')
    for name, indices in tracks.items():
        ensure(len(indices)==3 and len({r['frames']for r in rows if r['case']==name})==1, 'frame count or strata')
        for j in range(3):
            ensure({orders[i][j]for i in indices}=={0,1,2}, 'position unbalanced')
    return tracks,batches

def summarize(rows):
    tracks,batches = check(rows)
    out = dict(units=UNITS, launches=len(rows), frames=sum(r['frames']for r in rows),
               workloads=list(tracks), effects={}, levels={})
    for key in MEASURES:
        out['levels'][key] = [dict(median=median(b[i][key]for b in batches),
                                     high=max(b[i][key]for b in batches))for i in range(3)]
        effects=[]
        for i in (1,2):
            ratio=[b[i][key]/b[0][key] for b in batches]
            drop=[geometric_mean(ratio[:j]+ratio[j+1:])for j in range(len(ratio))]
            part=stats(ratio)
            part.update(ratios=ratio,omit_one_range=[min(drop),max(drop)],
                        within={n:stats([ratio[j]for j in sel])for n,sel in tracks.items()})
            effects.append(part)
        out['effects'][key]=effects
    return out

def rebuild(q):
    ensure(q['schema']=='balanced-engine/1' and len(q['arms'])==len(set(q['arms']))==3, 'format')
    return summarize(q['rows'])

if __name__=='__main__':
    q=json.loads(Path(sys.argv[1]).read_bytes())
    s=rebuild(q)
    ensure(s==q['result'],'summary mismatch')
    print('Verified',s['launches'],'launches',s['frames'],'frames')
    for j,label in enumerate(q['arms'][1:]):
        print(label,'vs',q['arms'][0])
        for k,t in s['effects'].items():
            a=t[j]
            print(k,round(100*(a['mean_ratio']-1),2),'%  higher',a['above'],'lower',a['below'],
                  'omit one ratio',*[round(v,4)for v in a['omit_one_range']])
