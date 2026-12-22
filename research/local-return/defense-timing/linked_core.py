"""Paired binary scores when intervening on an issued input can censor future events.

No game-specific fields. There is one ordered observation per clock tick, including
a final observation after the last command. Risk is evaluated at existing prefixes.
Predictions at the same tick precede the command. The earliest affected observation
is one tick later. The bounds are on scores, not on the value of a policy.
"""
import math
import numpy as np
from dataclasses import dataclass

def require(ok,why):
    if not ok:
        raise ValueError(why)

def vector(x,what):
    a=np.asarray(x)
    require(a.ndim==1 and a.dtype.kind in 'iufb' and np.isfinite(a).all(),what)
    return a

def bit(x,what):
    a=vector(x,what)
    require(((a==0)|(a==1)).all(),what)
    return a.astype(bool,copy=False)

def integral(x,what):
    a=vector(x,what)
    require(a.dtype.kind in 'iu' and np.max(a,initial=0)<2**61,what)
    return a.astype(np.int64,copy=False)

@dataclass(frozen=True)
class Windows:
    tick: np.ndarray
    label: np.ndarray      # -1 = incomplete. The realized event is observed at 1.
    action: np.ndarray     # -1 = fixed or excluded. Otherwise the first changed decision.
    tail: np.ndarray       # steps from action to the requested horizon
    prior_event: np.ndarray

def windows(scope,live,terminal,hit,change,tick,horizon):
    """Find observed labels, keeping lethal same-scope edges and unknown tails.

    scope is a contiguous event domain. A live interruption or scope change
    ends observation even if a later state has the original scope again.
    hit[u] is an event newly observed on reaching u. change[t] is true if the
    stipulated masking intervention changes the issued command at t.
    """
    require(type(horizon) is int and 1<=horizon<=4096,'horizon')
    scope=integral(scope,'scope');t=integral(tick,'ticks')
    live=bit(live,'live');terminal=bit(terminal,'terminal')
    hit=bit(hit,'hit');change=bit(change,'change')
    n=len(change)
    require(len(scope)==len(live)==len(terminal)==len(hit)==n+1,'one final state')
    require(not hit[0] and not np.any(live & terminal),'state flags')
    require(np.all(np.diff(t)>0) and np.all((t>=0)&(t<n)) and live[t].all(),'score clock')
    # The earliest invalid edge is also a possible observed terminal injury.
    edge=(~live[1:]) | (scope[1:]!=scope[:-1])
    ix=np.arange(n,dtype=np.int64)
    def first(select):
        return np.minimum.accumulate(np.where(select,ix,n)[::-1])[::-1][t]
    barrier=first(edge)+1
    last=t+horizon
    injury=first(hit[1:]&(scope[1:]==scope[:-1])&(live[1:]|terminal[1:]))+1
    event=(injury<=np.minimum(barrier,last))&(injury<=n)
    full=(last<barrier)&(last<=n)
    label=np.where(event,1,np.where(full,0,-1)).astype('i1')
    command=first(change)
    prior=event&(command<last)&(command<n)&(injury<=command)
    affected=(label>=0)&(command<last)&(command<n)&~prior
    action=np.where(affected,command,-1)
    tail=np.where(affected,last-command,0)
    require(np.all((tail>=0)&(tail<=horizon)),'support')
    return Windows(t,label,action,tail,prior)

def contrasts(reference,alternative,score,epsilon=1e-7):
    """Alternative minus reference. Clip likelihoods only to bound log loss."""
    p=vector(reference,'reference').astype('f8',copy=False)
    q=vector(alternative,'alternative').astype('f8',copy=False)
    require(p.shape==q.shape and ((0<=p)&(p<=1)&(0<=q)&(q<=1)).all(),'paired probabilities')
    if score=='brier':
        return (q-p)*(q+p),(q-p)*(q+p-2)
    require(score=='nll' and 0<epsilon<.5,'score or clipping')
    return np.log(np.maximum(1-p,epsilon))-np.log(np.maximum(1-q,epsilon)),np.log(np.maximum(p,epsilon))-np.log(np.maximum(q,epsilon))

def summarize(w,reference,alternative,score,weight=None,epsilon=1e-7):
    """Produce an auditable episode certificate using unnormalized weighted sums.

    For each action, labels in order of increasing remaining time must be a
    suffix of ones. The maximum and minimum are extrema of suffix sums of the
    paired score increments. Distinct first actions have no cross-constraints.
    """
    y=integral(w.label,'event');a=integral(w.action,'action');tail=integral(w.tail,'tail')
    t=integral(w.tick,'ticks');prior=bit(w.prior_event,'prior')
    d0,d1=contrasts(reference,alternative,score,epsilon)
    weights=vector(weight,'weight').astype('f8',copy=False) if weight is not None else np.ones(len(t))
    require(len(t)==len(y)==len(a)==len(tail)==len(d0)==len(weights)==len(prior),'aligned prefixes')
    require(np.all(np.diff(t)>0) and (t>=0).all() and (weights>0).all() and ((y>=-1)&(y<=1)).all(),'sample support')
    known=y!=-1;free=a>=0;fixed=known&~free
    require(np.all((a>=-1)&((tail>0)==free)) and (tail[~free]==0).all() and known[free].all(),'eligible changes')
    require(fixed[prior].all() and (y[prior]==1).all() and (a[free]>=t[free]).all(),'prefix consistency')
    require((np.diff(a[free])>=0).all(),'chronology')
    d0=d0*weights;d1=d1*weights
    require(np.isfinite(d0).all() and np.isfinite(d1).all() and math.isfinite(weights.sum()),'weights overflow')
    observed=np.where(y==1,d1,d0)
    acc=lambda x:float(np.sum(x,dtype='f8'))
    lo=np.minimum(d0,d1);hi=np.maximum(d0,d1)
    groups,idx,count=np.unique(a[free],return_index=True,return_counts=True)
    if len(groups):
        tail0=tail[free];y0=y[free]
        adj=np.diff(a[free])==0
        require((np.diff(tail0)[adj]>0).all() and (np.diff(y0)[adj]>=0).all(),'inconsistent shared labels')
        # Duplicate the empty suffix by explicitly allowing zero, no unseen event.
        delta=d1[free]-d0[free]
        run=np.cumsum(delta,dtype='f8')
        cost1=np.add.reduceat(d1[free],idx)
        cost0=np.add.reduceat(d0[free],idx)
        before=np.concatenate(([0.],run[idx[1:]-1]))
        low=cost1-np.maximum(0.,np.maximum.reduceat(run,idx)-before)
        high=cost1-np.minimum(0.,np.minimum.reduceat(run,idx)-before)
        obs=np.add.reduceat(observed[free],idx)
        ilow=np.add.reduceat(lo[free],idx)
        ihigh=np.add.reduceat(hi[free],idx)
        tol=1e-10*(1+np.maximum(abs(ilow),abs(ihigh)))
        require(np.all((ilow<=low+tol)&(low<=obs+tol)&(obs<=high+tol)&(high<=ihigh+tol)),'bounds do not nest')
        require(np.all((np.minimum(cost1,cost0)>=low-tol)&(np.maximum(cost1,cost0)<=high+tol)),'suffix endpoints')
        # Count only genuine differences, not round-off for constant-sign runs.
        low=np.minimum(obs,np.maximum(ilow,low))
        high=np.maximum(obs,np.minimum(ihigh,high))
        block=np.column_stack((groups,count,obs,low,high,ilow,ihigh))
    else:
        block=np.empty((0,7),dtype='f8')
    note=dict(score=score,eligible=len(y),observed=int(known.sum()),missing=int((~known).sum()),
              positive=int((y==1).sum()),shared_groups=len(groups),multiple=int((count>1).sum()),
              past_event=int(prior.sum()),uncertain=int(free.sum()),uncertain_positive=int(y[free].sum()),
              weight=acc(weights[known]),all_weight=acc(weights),fixed=acc(observed[fixed]),
              missing_min=acc(lo[~known]),missing_max=acc(hi[~known]))
    return note,block

def bounds(note,block):
    block=np.asarray(block,dtype='f8')
    require(block.shape==(note['shared_groups'],7) and np.isfinite(block).all(),'block shape')
    require((np.diff(block[:,0])>0).all() and (block[:,:2]==np.floor(block[:,:2])).all()
            and (block[:,0]>=0).all() and (block[:,1]>=1).all(),'block ids')
    require(block[:,1].sum()==note['uncertain'] and note['observed']+note['missing']==note['eligible'],'partition')
    require(0<=note['uncertain']<=note['observed'] and 0<=note['positive']<=note['observed'],'counts')
    _,_,seen,low,high,lo,hi=block.T
    require(np.all((lo<=low+1e-10)&(low<=seen+1e-10)&(seen<=high+1e-10)&(high<=hi+1e-10)),'nested evidence')
    base=note['fixed'];n=note['weight'];m=note['all_weight']
    require(0<=n<=m+1e-9 and (n>0)==(note['observed']>0) and (m>0)==(note['eligible']>0),'denominator')
    sums=[base+math.fsum(x)for x in (seen,low,high,lo,hi)]
    val=[v/n if n else None for v in sums]
    val+=[(sums[1]+note['missing_min'])/m if m else None,(sums[2]+note['missing_max'])/m if m else None]
    return dict(zip(('observed_gap','linked_low','linked_high','free_low','free_high','with_missing_low','with_missing_high'),val))

def decide(low,high,atol=1e-12):
    if low is None or high is None:return 'unobserved'
    return 'alternative' if high < -atol else 'reference' if low>atol else 'unidentified'

def aggregate(records,draws=10000,seed=882651):
    """Equal mass per eligible start. Bootstrap only whole starts."""
    require(type(draws)is int and draws>=0,'draws')
    require(len({key for key,_,_ in records})==len(records),'duplicate start')
    require(len({note['score']for _,note,_ in records})<=1,'mixed scores')
    rows=[(k,meta,block,bounds(meta,block))for k,meta,block in records]
    v=[r for r in rows if r[1]['observed']]
    fields=('eligible','observed','missing','positive','uncertain','uncertain_positive','past_event','shared_groups','multiple')
    report=dict(starts=len(rows),used=len(v),empty=[r[0]for r in rows if not r[1]['observed']],
                counts={k:sum(r[1][k]for r in rows)for k in fields},means={},boot={})
    if not rows:return report
    for k in rows[0][3]:
        a=np.array([r[3][k]for r in rows if r[3][k]is not None],dtype='f8')
        report['means'][k]=math.fsum(a)/len(a)if len(a)else None
        if len(a)>=2 and draws:
            rng=np.random.default_rng(seed)
            boot=a[rng.integers(0,len(a),size=(draws,len(a)))].mean(1)
            report['boot'][k]=[float(q)for q in np.quantile(boot,[.025,.975])]
    m=report['means']
    report['forced']=decide(m['linked_low'],m['linked_high'])
    report['forced_all']=decide(m['with_missing_low'],m['with_missing_high'])
    if not v:return report
    gap=m['observed_gap']
    report['narrowing']=(m['free_high']-m['free_low'])-(m['linked_high']-m['linked_low'])
    if abs(report['narrowing'])<1e-12:report['narrowing']=0.
    require(report['narrowing']>=0,'interval grew')
    changes=[]
    for _,meta,b,_ in v:
        signed=(b[:,4]-b[:,2])if gap<0 else (b[:,2]-b[:,3])
        changes.extend((signed/(meta['weight']*len(v))).tolist())
    changes.sort(reverse=True)
    report['min_groups']=0 if abs(gap)<=1e-12 else None
    if abs(gap)>1e-12:
        cumulative=np.cumsum(changes,dtype='f8')
        can=np.flatnonzero(cumulative>=abs(gap)-1e-12)
        if len(can):report['min_groups']=int(can[0]+1)
    require((report['min_groups']is None)==(report['forced']!='unidentified'),'sensitivity and bounds')
    report['forced_by_start']={s:sum(decide(x['linked_low'],x['linked_high'])==s for _,_,_,x in v)
                               for s in ('alternative','reference','unidentified')}
    return report
