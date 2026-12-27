"""Operational direction estimates at a bound, real action edge.
All predictors are computed from information available by the onset decision.
Outcomes and subsequent eligibility checks remain strictly offline.
"""
from collections import Counter
from itertools import combinations
import struct
import numpy as np

MODELS=('desired','facing','current','previous','recent','motion')
ACTION=('none','attack','air_attack','skill','dash','swap','other')
def check(ok,why):
    if not ok:raise ValueError(why)
def horizontal(mask):
    return int(bool(mask&2))-int(bool(mask&1))
def decode(blob,m):
    fields=[(k,'<f4'if k=='last'else'<i4')for k in ('tick','frame','face','want','last','state','action')]
    count,=struct.unpack_from('<i',blob,len(blob)-4)
    check(len(blob)==count*28+4 and count==len(m['tick']),'length')
    a=np.frombuffer(blob,dtype=fields,count=count)
    check(np.array_equal(a['tick'],m['tick']) and np.array_equal(a['frame'],m['unity']) and
        all(np.isin(a[k],(-1,0,1)).all() for k in ('face','want'))and np.all(np.isfinite(a['last']))and
        np.all((a['state']>=0)&(a['state']<2048))and np.all((a['action']>=0)&(a['action']<len(ACTION))),'actor flags')
    return a

def predict(face,want,held,previous,earlier,velocity):
    check(face in (-1,1)and want in (-1,1),'known orientation')
    return dict(desired=int(want),facing=int(face),current=horizontal(held)or int(face),
        previous=horizontal(previous)or int(face),
        recent=horizontal(previous)or horizontal(earlier)or int(face),
        motion=(1 if velocity>0 else -1)if abs(velocity)>1.e-5 else int(face))

def trials(m,a,names,horizon):
    n=len(a);pressed=m['pressed'].astype('i4');held=m['held'].astype('i4')
    valid=(held==m['requested'])&(m['sampled']==(1<<18)-1)&(m['unity']==m['bind'])
    room=m['room'];skull=m['skull'];code=a['state']
    clear=(m['hp']>0)&(m['scale']>0)&(m['blocked']==0)&(m['interacting']==0)&(m['dialogue']==0)
    edges=(pressed&32)>0
    for i in np.flatnonzero(edges).tolist():
        t=i+horizon;bad=[]
        if not valid[i] or not (held[i]&32):bad.append('input')
        if not code[i]&8:bad.append('unavailable')
        if code[i]&272:bad.append('already')
        if not a['face'][i]or not a['want'][i]:bad.append('orientation')
        if i+1<n:
            if not code[i+1]&256:bad.append('no_running')
            if not code[i+1]&16:bad.append('no_evading')
        meta=dict(tick=i,requested=horizontal(int(held[i])),head=names[int(skull[i])],
            on_ground=bool(code[i]&1),wall=bool(code[i]&6),action=ACTION[a['action'][i]],foe=bool(m['enemyCount'][i]>0))
        if t>=n:
            yield dict(meta,rejected=bad+['tail']);continue
        prior=0;older=0
        if i>=1 and room[i-1]==room[i]and skull[i-1]==skull[i]:
            prior=int(held[i-1])
            if i>=2 and room[i-2]==room[i]and skull[i-2]==skull[i]:older=int(held[i-2])
        observe=slice(i,t+1);effects=slice(i,t);later=slice(i+1,t)
        if np.any(room[observe]!=room[i])or np.any(m['roomAfter'][effects]!=room[i]):bad.append('room')
        if np.any(skull[observe]!=skull[i])or np.any(pressed[effects]&512):bad.append('swap')
        if not np.all(clear[observe]):bad.append('blocked')
        if not np.all(valid[effects]):bad.append('unconfirmed')
        if np.any(edges[later]):bad.append('another')
        if np.any(np.diff(m['taken'][observe])>0):bad.append('harm')
        d=meta['requested']
        if d and any(horizontal(int(k))==-d for k in held[later]):bad.append('reversed_later')
        if not d:bad.append('no_direction')
        dx=float(m['x'][t]-m['x'][i])
        if abs(dx)<.25:bad.append('small')
        if bad:
            yield dict(meta,rejected=bad,dx=dx)
            continue
        p=predict(a['face'][i],a['want'][i],int(held[i]),prior,older,float(a['last'][i]))
        yield dict(meta,rejected=[],pred=p,dx=dx,dy=float(m['y'][t]-m['y'][i]),result=1 if dx>0 else -1,
          adjacent_wall=bool((code[observe]&6).any()),response=names[int(m['why'][i])])

def tabulate(events):
    eligible=[r for r in events if not r['rejected']]
    results={k:sum(r['pred'][k]==r['result']for r in eligible)for k in MODELS}
    disagreements={}
    for a,b in combinations(MODELS,2):
        changed=[r for r in eligible if r['pred'][a]!=r['pred'][b]]
        left=sum(r['pred'][a]==r['result']for r in changed)
        disagreements[a+'_'+b]=dict(n=len(changed),left=left,right=len(changed)-left)
    return dict(attempts=len(events),valid=len(eligible),matches=results,
        opposite=sum(r['requested']!=r['result']for r in eligible),
        rejected=dict(Counter(k for r in events for k in r['rejected'])),paired=disagreements)

def by_group(events):
    keys=('head','on_ground','wall','action','foe')
    return {key:{str(g):tabulate([v for v in events if v[key]==g]) for g in sorted({r[key]for r in events})}for key in keys}
