"""Descriptive evaluation at actual pre-action observations; no counterfactual claims.
The input rows must come from a single chronological trajectory.
"""
from __future__ import annotations
import math

def ensure(ok,msg):
    if not ok:raise ValueError(msg)
def auc(labels,scores):
    ensure(len(labels)==len(scores),'labels')
    n1=sum(labels);n0=len(labels)-n1
    if not n1 or not n0:return None
    pairs=sorted(zip(scores,labels));below=0;numerator=0;start=0
    while start<len(pairs):
        end=start+1
        while end<len(pairs)and pairs[end][0]==pairs[start][0]:end+=1
        ones=sum(y for _,y in pairs[start:end]);zeros=end-start-ones
        numerator+=ones*(below+.5*zeros);below+=zeros;start=end
    return numerator/(n0*n1)

def describe(pairs):
    if not pairs:return {'n':0,'positive':0,'brier':None,'auc':None}
    scores=[r[0]for r in pairs];labels=[r[1]for r in pairs]
    ensure(all(type(y)is int and y in (0,1)for y in labels)and all(math.isfinite(s)and 0<=s<=1 for s in scores),'range')
    n=len(labels);prevalence=sum(labels)/n
    return dict(n=n,positive=sum(labels),prevalence=prevalence,forecast=math.fsum(scores)/n,
       brier=math.fsum((s-y)**2 for s,y in pairs)/n,constant_in_sample=prevalence*(1-prevalence),auc=auc(labels,scores))
def cumulative(mask):
    s=[0]
    for z in mask:s.append(s[-1]+int(z))
    return s
def horizon(states,steps):
    """Horizon at i uses later observations i+1 through i+steps inclusive."""
    length=len(states)
    ensure(length>0 and type(steps)is int and steps>0,'interval')
    ensure(all(type(t['frame'])is int and t['frame']==i and math.isfinite(t['counter'])and
             type(t['computed'])is bool and type(t['defense_button'])is bool for i,t in enumerate(states)),'trajectory order')
    changed=[False]+[b['scene']!=a['scene']or b['counter']<a['counter']for a,b in zip(states,states[1:])]
    hit=[False]+[b['counter']>a['counter']for a,b in zip(states,states[1:])]
    event=cumulative(hit);censor=cumulative(changed)
    values=[];by_button={True:[],False:[]};missing=boundary=truncated=multiple=0
    reliability=[[]for _ in range(5)]
    for i,st in enumerate(states):
        if not st['computed']:
            missing+=1;continue
        p=st['prediction']
        ensure(math.isfinite(p)and 0<=p<=1,'probability')
        if i+steps>=length:
            truncated+=1;continue
        if censor[i+steps+1]!=censor[i+1]:
            boundary+=1;continue
        n=event[i+steps+1]-event[i+1];multiple+=int(n>=2)
        sample=(p,int(n>0));values.append(sample);by_button[st['defense_button']].append(sample)
        reliability[min(4,int(p*5))].append(sample)
    ensure(missing+boundary+truncated+len(values)==length,'disjoint accounting')
    return dict(exposure=length,horizon=steps,missing=missing,scene_change_or_counter_reset=boundary,
       censored_end=truncated,multiple_events=multiple,overall=describe(values),
       button=describe(by_button[True]),no_button=describe(by_button[False]),
       bins=[describe(s)for s in reliability])
