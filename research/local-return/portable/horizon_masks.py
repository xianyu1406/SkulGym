"""Outcome visibility for fixed-horizon prediction in an episodic agent.
Inputs are observations, not model features. The functions return masks;
they never impute a negative when a trajectory ends early.
Only NumPy and the standard library are needed.
"""
import os
for k in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS'):os.environ[k]='1'
from collections import Counter
import numpy as np
def require(test,msg):
    if not test:raise ValueError(msg)
def ticks(x):
    a=np.asarray(x)
    require(a.ndim==1 and np.isfinite(a).all()and np.all(a>=0)and np.array_equal(a,a.astype('i8')),'tick values')
    a=a.astype('i8');require((np.diff(a)>0).all(),'duplicate or reversed tick')
    return a
def flags(a,n):
    x=np.asarray(a)
    require(x.ndim==1 and len(x)==n and np.isin(x,[0,1]).all(),'binary mask')
    return x.astype(bool)
def sparse(frame,episode,cumulative,eligible,stride=3,horizon=9,threshold=.25):
    time=ticks(frame);count=len(time);eligible=flags(eligible,count)
    u=np.asarray(episode);d=np.asarray(cumulative)
    require(u.shape==d.shape==time.shape and np.isfinite(d).all(),'sparse signals')
    require(type(stride)is int and stride>0 and type(horizon)is int and horizon>0 and horizon%stride==0 and threshold>=0,'sparse horizon')
    known=eligible.copy();y=np.full(count,-1,dtype='i1')
    for j in range(1,horizon//stride+1):
        if j>=count:known[:]=False;break
        known[:-j]&=(time[j:]==time[:-j]+j*stride)&(u[j:]==u[:-j])&(d[j:]>=d[:-j])
        known[-j:]=False
    origin=np.flatnonzero(known)
    y[origin]=(d[origin+horizon//stride]-d[origin]>threshold)
    return y
def dense(frame,episode,cumulative,live,terminal,eligible,horizon=9,threshold=.25):
    """Labels are -1 for unavailable, 0 for observed negative, 1 for observed positive.
    Only carry a negative label through the full duration of a live episode.
    A terminal observation can establish a positive, but cannot extend the episode.
    """
    time=ticks(frame);n=len(time);usable=flags(live,n);end=flags(terminal,n)
    eligible=flags(eligible,n);u=np.asarray(episode);d=np.asarray(cumulative)
    require(type(horizon)is int and horizon>=1 and threshold>=0,'dense horizon')
    require(d.shape==u.shape==time.shape and np.isfinite(d).all()and not (usable&end).any(),'dense observations')
    y=np.full(n,-1,'i1');eligible=eligible&usable
    contiguous=eligible.copy()
    for j in range(1,horizon+1):
        if j>=n:break
        pair=contiguous[:-j]&(time[j:]==time[:-j]+j)&(u[j:]==u[:-j])&(d[j:]>=d[j-1:-1])
        pos=pair&(usable[j:]|end[j:])&(d[j:]-d[:-j]>threshold)
        y[:-j][pos]=1
        contiguous[:-j]=pair&usable[j:]
        if j==horizon:y[:-j][contiguous[:-j]&(y[:-j]<0)]=0
    return y
def attribution(frame,episode,cumulative,live,terminal,origins,horizon=9,threshold=.25):
    """Assign each observed event to the first supported category.
    origins is an ordered sequence of (category, Boolean origin mask) tuples.
    Caller orders them from strictest to widest. Contact at time t is never
    explained by a forecast made at t. Do not count events on both sides.
    """
    t=ticks(frame);n=len(t);u=np.asarray(episode);d=np.asarray(cumulative)
    require(n>=1 and d.shape==u.shape==t.shape and np.isfinite(d).all()and type(horizon)is int and horizon>0 and threshold>=0,'event contract')
    alive=flags(live,n);end=flags(terminal,n)
    require(not (alive&end).any(),'conflicting terminal')
    named={name:flags(active,n)for name,active in origins}
    require(len(named)==len(origins)>0 and not {'boundary','absent'}&named.keys(),'category key')
    change=np.diff(d,prepend=d[0]);impacts=np.flatnonzero(change>threshold)
    labels=[];amount=Counter();freq=Counter();tail=Counter()
    for i in map(int,impacts):
        starts=[]
        if alive[i] or end[i]:
            for j in range(i-1,max(-1,i-horizon-1),-1):
                if not alive[j]or u[j]!=u[i]or t[j]+1!=t[j+1]or d[j+1]<d[j]:break
                starts.append(j)
        k='absent'if starts else 'boundary';lag=None
        for key,mask in named.items():
            hits=[j for j in starts if mask[j]]
            if hits:
                k=key;lag=i-hits[0];break
        f=float(change[i]);freq[k]+=1;tail[k]+=int(end[i]);amount[k]+=f
        labels.append([int(t[i]),k,lag,f,bool(end[i])])
    stats={k:dict(events=int(freq[k]),gross=float(amount[k]),ending=int(tail[k])) for k in list(named)+['absent','boundary']}
    require(sum(z['events']for z in stats.values())==len(impacts),'conservation')
    return dict(n=len(impacts),amount=float(change[impacts].sum(dtype='f8')),terminal_events=int(end[impacts].sum()),
                categories=stats,events=labels,decreases=int((change<0).sum()))
def metrics(probs,y,available):
    pred=np.asarray(probs,dtype='f8');y=np.asarray(y);ok=flags(available,len(pred));known=ok&(y!=-1)
    require(y.shape==pred.shape and np.isfinite(pred[ok]).all()and np.all((pred[ok]>=0)&(pred[ok]<=1))and np.isin(y,[-1,0,1]).all(),'bad scores')
    p=pred[known];outcome=y[known]
    n=int(known.sum());total=int(ok.sum());pos=int(outcome.sum());unk=total-n
    return dict(origins=total,n=n,positive=pos,unknown=unk,rate=pos/n if n else None,
       bounds=[pos/total,(pos+unk)/total]if total else None,
       mean_p=float(p.mean())if n else None,brier=float(((p-outcome)**2).mean())if n else None,
       nll=float(-np.log(np.clip(np.where(outcome,p,1-p),1e-7,1)).mean())if n else None)
def tests():
    t=np.arange(33);u=np.ones_like(t);d=(t>=9).astype('f8');on=np.ones_like(t,dtype=bool);off=~on
    full=dense(t,u,d,on,off,on);assert np.all(full[:9]==1)and full[9]==0 and np.all(full[-9:]==-1)
    assert np.array_equal(sparse(t[::3],u[::3],d[::3],on[::3]),full[::3])
    z=on.copy();z[9:]=False
    assert dense(t,u,d,z,off,on)[0]==-1
    assert dense(t,u,d,z,t==9,on)[0]==1
    assert dense(t,u,d,z,t==9,on)[8]==1
    assert dense(t,u,d*0,z,t==9,on)[0]==-1
    assert dense(t,u,d*0,z,t==9,on,horizon=6)[0]==0
    idx=np.delete(t,5);assert dense(idx,u[idx],d[idx],on[idx],off[idx],on[idx])[0]==-1
    old=u.copy();old[9:]+=1
    assert dense(t,old,d,on,off,on)[0]==-1
    assert sparse(t[::3],old[::3],d[::3],on[::3])[0]==-1
    early=dense(t,u,d,z,t==9,on,horizon=21);assert early[0]==1
    late=sparse(t[::3],u[::3],d[::3],on[::3],horizon=21);assert late[0]==1
    U=attribution(t,u,d,z,t==9,[('sparse',t==0),('dense',on)])
    assert U['categories']['sparse']['ending']==1 and U['n']==1
    U=attribution(t,old,d,on,off,[('trace',t==9)])
    assert U['categories']['boundary']['events']==1
    U=attribution(t,u,d,on,off,[('trace',t==9)])
    assert U['categories']['absent']['events']==1
    U=attribution(t,u,d,on,off,[('trace',t==0)])
    assert U['events'][0][2]==9
    assert metrics([.5,.5,.5],[1,-1,0],[1,1,1])['bounds']==[1/3,2/3]
    for f in (np.array([0,1,1]),np.array([1,0]),np.array([-1,1]),np.array([0,1.25])):
        try:ticks(f)
        except ValueError:continue
        raise AssertionError('malformed time accepted')
    print('PASS right censoring, simultaneous events, unseen negatives, terminal outcomes, gaps, clock order and event accounting')
if __name__=='__main__':tests()
