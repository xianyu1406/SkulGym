"""Passive recent input-response summaries for a uniformly sampled trajectory.
This library issues no action. A low response is not a verified pathfinding error.
An adapter maps actions into exclusive progress directions and states into units.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
import numpy as np
from collections import defaultdict,Counter
from statistics import mean,median
import math
def require(ok,msg):
    if not ok:raise ValueError(msg)
def windows(x,cfg,h):
    t=x['t'];s=cfg['stride'];w=h//s
    require(0<s<=h and h%s==0 and 0<=cfg['small']<cfg['moved']and .5<cfg['concentration']<=1,'thresholds')
    require(t.ndim==1 and len(t)>=2 and np.all(np.diff(t)>0)and np.all(np.diff(t)<=s),'sampling order')
    require(all(x[k].shape==t.shape and np.isfinite(x[k]).all()for k in x),'sample data')
    for k in ('left','right','interact'):
        require(np.all(np.diff(x[k])>=0)and np.all(np.diff(x[k])<=np.diff(t)),'command counters')
    require(np.all(np.diff(x['left']+x['right'])<=np.diff(t)),'exclusive direction')
    # No future value participates in trigger selection. Keep the last
    # decision, even if its follow-up is missing.
    idx=np.arange(w,len(t))
    if not len(idx):return []
    a=idx-w
    keep=(t[idx]-t[a]==h)
    high=x['x'][a].copy();low=x['x'][a].copy()
    for j in range(w+1):
        y=a+j
        keep&=x['valid'][y]&x['live'][y]&(x['location'][y]==x['location'][idx])&(x['room'][y]==x['room'][idx])
        high=np.maximum(high,x['x'][y]);low=np.minimum(low,x['x'][y])
    def dif(k):return x[k][idx]-x[k][a]
    L=dif('left');R=dif('right')
    keep&=(dif('interact')==0)&(dif('kills')==0)&(dif('output')<=cfg['output'])&(dif('output')>=0)
    keep&=np.maximum(L,R)>=cfg['concentration']*h
    span=high-low;vertical=np.abs(dif('y'));damage=dif('taken')
    count=np.flatnonzero(keep);result=[];prior=None
    for j in count:
        k=int(idx[j]);t0=int(t[k]);scope=int(x['room'][k]);label='%016x'%int(x['location'][k])
        direction=1 if R[j]>L[j]else -1;bucket='low'if span[j]<=cfg['small']else'moved'if span[j]>=cfg['moved']else'middle'
        current=(scope,label,direction,bucket)
        first=prior!=(current,t0-s)
        prior=current,t0
        item=dict(t=t0,room=scope,layout=label,horizon=int(h),sign=direction,similarity=float(max(R[j],L[j])/h),bucket=bucket,
             first=first,x_span=float(span[j]),vertical=float(vertical[j]),before=float(damage[j]),prior_hurt=bool(damage[j]>cfg['injury']),
             cleared=bool(x['cleared'][k]),historical_checks=int(x['checks'][k]-x['checks'][a[j]]),
             observed_queries=int(x['scores'][k]-x['scores'][a[j]])if 'scores'in x else None)
        result.append((k,item))
    return result
def outcomes(x,cfg,h):
    triggers=windows(x,cfg,h);s=cfg['stride'];items=[]
    for i,entry in triggers:
        j=i+1
        value=None;gross=None;cost=None;reason='incomplete'
        if j<len(x['t'])and x['valid'][j]:
            same=x['room'][i]==x['room'][j]and x['location'][i]==x['location'][j]
            elapsed=int(x['t'][j]-x['t'][i])
            if not same:reason='transition'
            else:
                diff=float(x['taken'][j]-x['taken'][i])
                if diff<0:reason='reset'
                elif elapsed==s or diff>cfg['injury']:
                    value=diff>cfg['injury'];gross=diff;cost=elapsed
                    reason='full' if elapsed==s else'observed_before_end'
        items.append(dict(entry,future=value,amount=gross,observed_steps=cost,reason=reason))
    return items
def summarise(rows):
    seen=[q for q in rows if q['future']is not None]
    per=defaultdict(list);freq=Counter();reasons=Counter()
    for q in rows:
        freq[q['layout']]+=1;reasons[q['reason']]+=1
        if q['future']is not None:per[q['unit']].append(int(q['future']))
    npos=sum(int(x['future'])for x in seen)
    names=sorted(freq,key=lambda k:(-freq[k],k))
    held=names[0]if names else None
    rest=[q for q in rows if q['layout']!=held];rs=[q for q in rest if q['future']is not None]
    nr=sum(int(q['future'])for q in rs)
    return dict(n=len(rows),known=len(seen),positive=npos,units=len({q['unit'] for q in rows}),
       affected_units=len({q['unit']for q in seen if q['future']}),rooms=len({(q['unit'],q['room'])for q in rows}),
       layouts=len(freq),leading=held,leading_count=freq[held],reasons=dict(reasons),
       remaining=len(rest),rest_units=len({q['unit']for q in rest}),rest_known=len(rs),rest_positive=nr,
       cleared=sum(q['cleared']for q in rows),prior_hurt=sum(q['prior_hurt']for q in rows),vertical_above_one=sum(q['vertical']>1 for q in rows),
       checks_zero=sum(q['historical_checks']==0 for q in rows),observed=sum(q['observed_queries']is not None for q in rows),
       no_query=sum(q['observed_queries']==0 for q in rows),positive_no_query=sum(q['observed_queries']==0 and q['future']is True for q in rows),
       amount=sum(q['amount']for q in seen),macro_units=len(per),pooled=npos/len(seen)if seen else None,
       macro=mean([mean(v)for v in per.values()])if per else None,
       labels=[npos/len(rows),(npos+len(rows)-len(seen))/len(rows)]if rows else None)
def grouped(rows):
    output={};w={};available={};a=defaultdict(lambda:defaultdict(list))
    for z in rows:
        if z['future']is not None:a[z['unit']][z['bucket']].append(int(z['future']))
    for k in ('low','middle','moved'):
        group=[z for z in rows if z['bucket']==k]
        output[k]=summarise(group)
        output[k]['first']=summarise([z for z in group if z['first']])
        for key in ('cleared','prior_hurt'):
            for v in (False,True):output[k][key+'_'+str(v)]=summarise([z for z in group if z[key]==v])
    per={k:mean(v['low'])-mean(v['moved'])for k,v in a.items()if v['low']and v['moved']}
    output['paired']=dict(n=len(per),estimate=mean(per.values())if per else None,positive=sum(v>0 for v in per.values()),both=per)
    return output
def tests():
    cfg=dict(stride=60,concentration=.9,small=1.,moved=3.,injury=.25,output=.1)
    t=np.arange(0,420,60);z=np.zeros(len(t),dtype=int)
    q=dict(t=t,left=z.copy(),right=t.copy(),x=z.copy(),y=z.copy(),room=z.copy(),location=z.copy(),valid=z==0,live=z==0,cleared=z==0,
            taken=z.copy(),output=z.copy(),kills=z.copy(),interact=z.copy(),checks=z.copy())
    a=windows(q,cfg,180)
    require(len(a)==4 and a[0][1]['first']and not a[1][1]['first'],'spell boundaries')
    require(outcomes(q,cfg,180)[-1]['future']is None,'unobserved final')
    p={k:v.copy()for k,v in q.items()};p['taken'][4:]=1;p['y'][4:]=3
    require(windows(p,cfg,180)[0]==a[0]and outcomes(p,cfg,180)[0]['future']is True,'no future leakage')
    p['live'][4:]=False
    require(outcomes(p,cfg,180)[0]['future']is True,'terminal positive')
    p['room'][4:]=1;require(outcomes(p,cfg,180)[0]['future']is None,'wrong room')
    p=dict(q,left=t.copy(),right=z.copy(),x=-q['x'])
    require([i for i,x in windows(p,cfg,180)]==[i for i,x in a]and windows(p,cfg,180)[0][1]['sign']==-1,'reflection')
    require(windows(dict(q,x=q['x']+51),cfg,180)==a,'translation')
    require(windows(dict(q,live=z>0),cfg,180)==[],'not active')
    require(windows(dict(q,interact=t),cfg,180)==[],'interacting')
    require(windows(dict(q,x=t),cfg,180)[0][1]['bucket']=='moved','positive progress')
    bad=dict(q,t=t[::-1])
    try:windows(bad,cfg,180)
    except ValueError:pass
    else:raise ValueError('reverse time')
    print('PASS causal movement history, mirror, translation, window edge, future censoring, overlapping spells and transitions')
if __name__=='__main__':tests()
