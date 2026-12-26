"""Independent arithmetic for held-out actor measurements. Run with Python -B -S."""
from pathlib import Path
from work_example import ratio_interval
from statistics import geometric_mean,median
from math import isfinite
import json
FIELDS=('inputs','combat','seconds','outer','cpu10k','peak_mib','max_planner_ms','p99_ms','death')
def evaluate(dataset):
    if dataset['schema']!=list(FIELDS)or len(dataset['blocks'])!=6:raise ValueError('release schema')
    blocks=[];modes=('stock','reference','candidate')
    for record in dataset['blocks']:
        if sorted(record)!=sorted(modes):raise ValueError('conditions')
        values={}
        for label,items in record.items():
            if len(items)!=2:raise ValueError('independent replicas')
            data=[]
            for item in items:
                z=dict(zip(FIELDS,item,strict=True))
                if any(v is not None and(type(v)not in (int,float)or not isfinite(v))for v in z.values()):raise ValueError('measurement')
                n,c=z['inputs'],z['combat'];t,o=z['seconds'],z['outer']
                if not(type(n)is type(c)is int and 0<=c<=n<=38400 and n>0 and o>=t>0 and z['death']in (0,1)):
                    raise ValueError('coverage')
                if (label=='stock')!=(z['max_planner_ms']is None)or (label=='stock')!=(z['p99_ms']is None):raise ValueError('unmeasured cost')
                z.update(rate=n/t,opportunities=c/t,including_start=n/o,opportunities_including_start=c/o)
                data.append(z)
            values[label]=data
        blocks.append(values)
    totals={};paired={}
    for label in modes:
        rows=[v for b in blocks for v in b[label]]
        n=sum(z['inputs']for z in rows);g=sum(z['combat']for z in rows);wall=sum(z['seconds']for z in rows)
        totals[label]=dict(controls=n,combat=g,rate=n/wall,opportunities=g/wall,early_deaths=sum(z['death']for z in rows),
              max_planner_median_ms=median(z['max_planner_ms']for z in rows)if label!='stock'else None)
    for u,v in [('candidate','stock'),('reference','stock'),('candidate','reference')]:
        r=paired[u+'_'+v]={}
        for name in ('rate','opportunities','including_start','opportunities_including_start','cpu10k','peak_mib','max_planner_ms','p99_ms'):
            ratios=[]
            for z in blocks:
                a=[item[name]for item in z[u]];b=[item[name]for item in z[v]]
                if any(x is None or x<=0 for x in a+b):continue
                ratios.append(geometric_mean(a)/geometric_mean(b))
            r[name]=ratio_interval(ratios)if len(ratios)==len(blocks)else None
    return dict(totals=totals,paired=paired)
def example():
    return evaluate(json.loads((Path(__file__).parent/'data/candidate-work.json').read_bytes()))
if __name__=='__main__':print(json.dumps(example(),indent=2,allow_nan=False))
