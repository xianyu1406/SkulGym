"""Paired score sensitivity where predictions exist but binary targets can be missing.
No assumption of independent frames. Each unknown observation gets the SAME outcome
for both models. Bounds are deterministic on the finite table, not confidence intervals.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[k]='1'
import numpy as np
from itertools import product
from math import isclose
from statistics import mean
def require(q,s):
    if not q:raise ValueError(s)
def losses(p,kind):
    p=np.asarray(p,dtype='f8')
    require(p.ndim==1 and np.isfinite(p).all()and ((0<=p)&(p<=1)).all(),'invalid probabilities')
    if kind=='nll':return -np.log(np.clip(1-p,1e-7,1)),-np.log(np.clip(p,1e-7,1))
    if kind=='brier':return p**2,(1-p)**2
    raise ValueError('score')
def contrast(reference,candidate,labels,kind='nll'):
    y=np.asarray(labels);a0,a1=losses(reference,kind);b0,b1=losses(candidate,kind)
    require(a0.shape==b0.shape==y.shape and np.isin(y,[-1,0,1]).all(),'aligned labels')
    known=y>=0;n=len(y);m=int(known.sum())
    d0=b0-a0;d1=b1-a1
    observed=np.where(y==1,d1,d0)[known]
    unknown=~known
    lo=np.minimum(d0,d1)[unknown];hi=np.maximum(d0,d1)[unknown]
    return dict(n=n,known=m,unknown=n-m,positive=int((y==1).sum()),
       observed=float(observed.mean())if m else None,
       min_difference=float((observed.sum()+lo.sum())/n)if n else None,
       max_difference=float((observed.sum()+hi.sum())/n)if n else None)
def across_episodes(items,draws=10000,seed=701192):
    valid=[q for q in items if q['n']];diff=[q['observed']for q in valid if q['known']]
    lo=[z['min_difference']for z in valid];hi=[z['max_difference']for z in valid]
    def avg(x):return mean(x)if x else None
    result=dict(assigned=len(items),active=len(valid),observed_units=len(diff),cases_better=sum(v<0 for v in diff),
        windows=sum(t['n']for t in valid),known=sum(q['known']for q in valid),positive=sum(q['positive']for q in valid),
        estimate=avg(diff),label_interval=[avg(lo),avg(hi)]if valid else None,episode_interval=None)
    if len(diff)>=2 and max(diff)!=min(diff):
        values=np.asarray(diff);i=np.random.default_rng(seed).integers(0,len(diff),size=(draws,len(diff)))
        stats=np.sort(values[i].mean(axis=1))
        result['episode_interval']=[float(stats[int(np.ceil(draws*q))-1])for q in (.025,.975)]
    return result
def tests():
    p=np.asarray([.002,.8,.57,.7]);q=np.asarray([.014,.68,.41,.9])
    for metric in ['nll','brier']:
        for row in product((-1,0,1),repeat=4):
            comp=contrast(p,q,row,metric)
            scores=[]
            for labels in product(*[(0,1)if v==-1 else(v,)for v in row]):
                def value(k):
                    if metric=='nll':return float(np.mean(-np.log(np.where(labels,k,1-k))))
                    return float(np.mean((np.array(labels)-k)**2))
                scores.append(value(q)-value(p))
            require(isclose(comp['min_difference'],min(scores),abs_tol=1e-10)and isclose(comp['max_difference'],max(scores),abs_tol=1e-10),'bounds')
        zero=contrast(q,q,[-1]*4,metric)
        require(zero['min_difference']==zero['max_difference']==0 and zero['observed']is None,'matching predictors')
        a=contrast([.1],[.5],[0],metric);b=contrast([.9]*12,[.5]*12,[0]*12,metric)
        require(isclose(across_episodes([a,b])['estimate'],(a['observed']+b['observed'])/2,abs_tol=1e-12),'macro weights')
        require(contrast([],[],[],metric)['min_difference']is None,'empty')
    for pred,target in [([1.01],[1]),([float('nan')],[0]),([.3],[2]),([.1],[])]:
        try:contrast(pred,pred,target)
        except ValueError:continue
        raise AssertionError('bad input accepted')
    print('PASS 162 label patterns by enumeration, shared outcomes, macro versus pooled, empty and malformed rows')
if __name__=='__main__':tests()
