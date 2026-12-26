"""Reconstruct counterbalanced fixed-work contrasts; no game, data library or internet needed."""
from collections import Counter
from itertools import permutations
from statistics import geometric_mean
from pathlib import Path
import json,sys,math

CONTRASTS={'earlier_jobs':(0,1),'current_jobs':(2,3),'fixed_default':(0,2),'fixed_one':(1,3),'combined':(0,3)}
FIELDS=('active','cold','preparation','reset','cpu10k','private','p95','p99','mean')
def ensure(x,s):
    if not x:raise ValueError(s)

def metric(rows):
    keys={x['cell']:x for x in rows}
    return {k:{**{name:v[name]for name in FIELDS},'hz':v['frames']/v['active'],
               'inclusive_hz':v['frames']/v['cold']}for k,v in keys.items()}

def delta(values):
    return dict(ratios=values,ratio=geometric_mean(values),low=min(values),high=max(values),above=sum(v>1 for v in values))

def compute(records):
    ensure(len(records)==32 and len({r['signature']for r in records})==32,'unique balanced rows')
    ensure({x['scene']for x in records}=={'tree','hero'},'workload')
    default={r['workers']for r in records if r['cell']%2==0}
    ensure(len(default)==1 and min(default)>1,'default worker regime')
    for j,r in enumerate(records):
        ensure(r['block']==j//4 and r['position']==j%4 and type(r['cell'])is int and r['cell']in range(4),'order')
        ensure(all(type(r[k])in (int,float) and math.isfinite(r[k])and r[k]>0 for k in FIELDS),'measurement')
        ensure(r['p95']<=r['p99']and r['active']<=r['cold'] and r['workers']==(1 if r['cell']%2 else min(default)),'conditions')
        ensure(type(r['frames'])is int and r['frames']==r['steps']==r['calls']>0 and r['complete']is True,'actual workload')
    out={}
    for scene in ('tree','hero'):
        items=[x for x in records if x['scene']==scene]
        ensure(len(items)==16 and len({(x['mask'],x['frames'])for x in items})==1,'conditioned inputs')
        groups=[[x for x in items if x['block']==i]for i in sorted({r['block']for r in items})]
        ensure(len(groups)==4 and all(len(x)==4 for x in groups),'scope')
        orders=[[x['cell']for x in block]for block in groups]
        ensure(all(sorted(z)==list(range(4))for z in orders)and all(len(set(z))==4 for z in zip(*orders)),'positional balance')
        ensure(Counter((a,b)for group in orders for a,b in zip(group,group[1:]))==Counter(permutations(range(4),2)),'adjacency')
        if not all(z['aligned']is True for z in items):
            out[scene]=dict(comparable=False,reason='state divergence');continue
        blocks=[metric(b)for b in groups];fields=sorted(blocks[0][0])
        cells={str(k):{n:geometric_mean(b[k][n]for b in blocks)for n in fields}for k in range(4)}
        effects={label:{n:delta([b[j][n]/b[i][n]for b in blocks])for n in fields}for label,(i,j)in CONTRASTS.items()}
        interaction={n:delta([(b[3][n]/b[2][n])/(b[1][n]/b[0][n])for b in blocks])for n in fields}
        out[scene]=dict(comparable=True,geometric_means=cells,contrasts=effects,jobs_by_environment=interaction)
    return dict(clients=len(records),frames=sum(r['frames']for r in records),default_workers=min(default),scenes=out)

def verify(path):
    data=json.loads(Path(path).read_bytes())
    v=compute(data['samples'])
    ensure(data['schema']=='engine-era/1'and v==data['result'],'summary differs')
    print('Verified controlled frames',v['frames'],'clients',v['clients'])
    for name,s in v['scenes'].items():
        if not s['comparable']:
            print(name,'diverged');continue
        for label,d in s['contrasts'].items():
            print(name,label,'change % (active Hz, incl. Hz, CPU, private, p99)',
                  *[round(100*(d[k]['ratio']-1),2)for k in ('hz','inclusive_hz','cpu10k','private','p99')])
    return v
if __name__=='__main__':verify(sys.argv[1])
