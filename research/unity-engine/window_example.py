"""Portable example: inspect all measured horizons, with one action per context.
Only paired aggregate differences are retained, never the original button or actor state.
"""
from __future__ import annotations
from pathlib import Path
from math import isfinite
from statistics import mean
import json

def series(changes,horizon):
    if type(horizon)is not int or not 1<=horizon<=100000 or not changes:raise ValueError('observed horizon')
    active=(0,0,0);rows=[];last=0
    for entry in changes:
        step,*v=entry
        if type(step)is not int or not last<step<=horizon or len(v)!=3 or not all(type(x)in (float,int)and isfinite(x)for x in v):
            raise ValueError('invalid paired change')
        if last==0 and step!=1:raise ValueError('missing start')
        if last:rows.extend([active]*(step-last))
        active=tuple(v);last=step
    rows.extend([active]*(horizon-last+1))
    return rows

def summarize(data):
    n=data['horizon'];cases=[series(q,n)for q in data['runs']]
    if not cases or data['primary']not in data['checkpoints']:raise ValueError('scope')
    out={}
    for step in data['checkpoints']:
        if type(step)is not int or not 1<=step<=n:raise ValueError('checkpoint')
        selected=[x[step-1]for x in cases]
        out[str(step)]=dict(less_injury=sum(x[0]>0 for x in selected),higher_gross=sum(x[2]>0 for x in selected),
          lower_gross=sum(x[2]<0 for x in selected),mean_avoided=mean(x[0]for x in selected),
          mean_gross_change=mean(x[2]for x in selected),paired=selected)
    onset=[next((i for i,v in enumerate(x,1)if v[2]>0),None)for x in cases]
    return dict(summary=out,first_positive_gross=onset,n_accepted=len(cases),primary=data['primary'])
def example():
    return summarize(json.loads((Path(__file__).parent/'data/action-windows.json').read_bytes()))
if __name__=='__main__':print(json.dumps(example(),indent=2,allow_nan=False))
