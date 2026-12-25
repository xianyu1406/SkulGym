"""Recompute paired changes and finite bootstrap intervals on exported aggregate measurements.
Python standard library only. Cases, not observations within a case, are the sampling units.
"""
from pathlib import Path
from math import isclose,log,exp,isfinite
from statistics import mean
from itertools import combinations_with_replacement
from collections import Counter
from math import factorial,prod
import json
def ratio_interval(values):
    n=len(values)
    if not 1<=n<=6 or not all(z>0 and isfinite(z)for z in values):raise ValueError('positive balanced sample required')
    # Repeated index sequences with the same multiplicities have the same mean.
    # Weight unique combinations to reproduce uniform ordered draws with replacement.
    v=sorted(map(log,values));frequencies=[]
    for ids in combinations_with_replacement(range(n),n):
        count=factorial(n)//prod(factorial(k)for k in Counter(ids).values())
        frequencies.append((exp(mean(v[i]for i in ids)),count))
    frequencies.sort()
    if sum(k for _,k in frequencies)!=n**n:raise ValueError('bootstrap cardinality')
    def quantile(p):
        rank=p*(n**n-1);lo=int(rank);previous=0;a=None
        for score,count in frequencies:
            previous+=count
            if a is None and previous>lo:a=score
            if previous>lo+1 or n==1:return a+(rank-lo)*(score-a)
        raise ValueError('rank')
    return (exp(mean(v)),quantile(.025),quantile(.975))
def assess(cases,key):
    votes={k:[]for k in ('input','share','combat')};delta=[];zero=0
    for block in cases:
        def values(side):
            x=block[key][side]
            if len(x)!=2:raise ValueError('replication')
            if not all(type(n)is int and type(c)is int and 0<=c<=n and n>0 and isfinite(t)and t>0 for n,c,t in x):
                raise ValueError('counts or time')
            return {'input':[n/t for n,c,t in x],'combat':[c/t for n,c,t in x],'share':[c/n for n,c,t in x]}
        a=values('candidate');b=values('reference')
        if key!='observed'and len({q[0]for s in ('candidate','reference')for q in block[key][s]})!=1:raise ValueError('input mismatch')
        delta.append(mean(a['combat'])-mean(b['combat']))
        if min(a['combat']+b['combat'])==0:zero+=1
        for k in votes:
            if min(a[k]+b[k])>0:votes[k].append((prod(a[k])/prod(b[k]))**.5)
    results={k:ratio_interval(val)if len(val)==len(cases)else None for k,val in votes.items()}
    if not zero and not isclose(results['input'][0]*results['share'][0],results['combat'][0],rel_tol=1.e-10):
        raise ValueError('decomposition')
    return dict(ratios=results,zero_blocks=zero,mean_rate_difference=mean(delta))
def evaluate(data):
    if data['format']!=1:raise ValueError('version')
    report={}
    for label,x in data['groups'].items():
        raw=x['cases'];bounds=x['first_hit_limits']
        if len(raw)!=6 or len(bounds)!=6:raise ValueError('origin count')
        if any(a>b for a,b in bounds):raise ValueError('inverted time bounds')
        report[label]={k:assess(raw,k)for k in ('observed','local','shared')}
        report[label]['bounds']=[mean(v[i]for v in bounds)for i in (0,1)]
    return report
if __name__=='__main__':
    measured=json.loads((Path(__file__).parent/'data/work-sample.json').read_bytes())
    print(json.dumps(evaluate(measured),indent=2,allow_nan=False))
