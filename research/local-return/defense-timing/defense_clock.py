"""Read a defense from its command forward and an injury from its observation backward.

All decisions at t precede the next state. The last array entry is an outcome
observation with no additional decision. Action readiness is a game signal, not
a guarantee of cancellation, reachability, immunity or counterfactual success.
"""
from collections import Counter
import math
import numpy as np

LIVE=1;TERMINAL=2;DASH=4;SWAP=8;DEFEND=16;COVER=32;POSE=64;ACK=128
INJURY=256;DREADY=512;SREADY=1024;PROJECT=2048;ATTACK=4096;NEW=8192
HAZARD=16384;HOSTILE=32768
COMMAND=DASH|SWAP
READY=DREADY|SREADY
BACK=('boundary','fresh_action','early_ready','late_ready','not_ready')
FORWARD=('hit','completed','competing','censored')
EXPIRY=('under_flag','within_12','later','unknown')
def require(x,why):
    if not x:raise ValueError(why)

def edges(bits):
    a=np.asarray(bits)
    require(a.dtype.kind in 'iu'and a.ndim==1 and len(a)>1,'clock')
    require(np.all((a>=0)&(a<=65535))and not(int(a[-1])&COMMAND),'invalid command')
    require(not np.any((a&3)==3)and not(int(a[0])&INJURY),'terminal states')
    k=(a&COMMAND).astype('u1')
    previous=np.empty_like(k);previous[0]=0;previous[1:]=k[:-1]
    return k&~previous

def old_windows(a,new):
    # Mirror the original 12-tick denominators, which exclude the final state.
    n=len(a)-1;u=a[:-1]
    recent=np.flatnonzero(new[:-1]&DASH)
    starts=recent[(u[recent]&(LIVE|COVER|DEFEND))==(LIVE|DEFEND)]
    def continuous(t,h):
        if t+h>=n:return False
        return bool(np.all((a[t+1:t+h+1]&(LIVE|NEW))==LIVE))
    count=Counter();accepted=[]
    for i in starts:
        t=int(i)
        if not continuous(t,5):continue
        count['full5']+=1
        if not int(a[t+1])&ACK or np.any(new[t+1:t+6]&DASH):continue
        count['known']+=1
        if not np.any(a[t+1:t+6]&POSE):continue
        count['executed']+=1
        if not continuous(t,12)or np.any(new[t+1:t+13]&DASH):continue
        count['followed']+=1
        seen=a[t+1:t+13]
        if not np.any(seen&PROJECT):continue
        count['projected']+=1
        if np.any(seen&INJURY):
            count['paid']+=1
        else:
            accepted.append(t)
    count['starts']=len(starts);count['protected']=len(accepted)
    require(count['projected']==count['protected']+count['paid'],'legacy split')
    return {k:count[k]for k in ('starts','full5','known','executed','followed','projected','protected','paid')},accepted

def follow(a,new,t,horizon,competing=True):
    """Competing command at u changes observation u+1 at the earliest."""
    require(horizon>12,'later observations required')
    flagged=False;expired=None
    for step in range(1,horizon+1):
        ix=t+step
        if ix>=len(a):return 'censored',None,None,None
        if competing and step>1 and new[ix-1]&COMMAND:
            return 'competing',step-1,None,None
        status=int(a[ix])
        if status&NEW or not status&(LIVE|TERMINAL):
            return 'censored',step,None,None
        if step<=5 and status&COVER:flagged=True
        if flagged and expired is None and not status&COVER and status&LIVE:expired=step
        if status&INJURY:
            require(step>12,'initial window not protected')
            bucket='unknown'
            if flagged and expired is not None:
                bucket='within_12'if step-expired<12 else'later'
            elif flagged and status&COVER:
                bucket='under_flag'
            return 'hit',step,bucket,expired
        if status&TERMINAL:return 'censored',step,None,None
    return 'completed',horizon,None,None

def backward(a,new,tick):
    """Partition every injury. A short or broken prefix stays unknown."""
    h=int(tick);require(h>0 and int(a[h])&INJURY,'injury clock')
    if h<12 or int(a[h])&NEW or not int(a[h])&(LIVE|TERMINAL):
        return 'boundary',None,None,False,False,False
    prev=a[h-12:h]
    if not np.all(prev&LIVE) or np.any(prev[1:]&NEW):
        return 'boundary',None,None,False,False,False
    action=bool(np.any(new[h-12:h]))
    state='fresh_action'if action else'early_ready'if np.any(prev[:-2]&READY)else'late_ready'if np.any(prev&READY)else'not_ready'
    last_action=None;last_flag=None
    for j in range(h-1,max(-1,h-61),-1):
        if int(a[j+1])&NEW or not int(a[j])&LIVE:break
        if last_action is None and new[j]:last_action=h-j
        if last_flag is None and int(a[j])&COVER:last_flag=h-j
        if last_action is not None and last_flag is not None:break
    available=bool(np.any(((prev[:-2]&READY)!=0)&((prev[:-2]&COVER)==0)))
    return state,last_action,last_flag,bool(np.any(prev&ATTACK)),available,bool(np.any(prev&HAZARD))

def parse(bits,amount,expected=None,details=False):
    a=np.asarray(bits);new=edges(a);inj=np.flatnonzero(a&INJURY)
    require(len(inj)==len(amount) and np.all(np.isfinite(amount))and np.all(np.asarray(amount)>.25),'event amounts')
    old,accepted=old_windows(a,new)
    if expected is not None:
        for k,v in expected.items():require(old[k]==v,'legacy mismatch '+k+' '+str((old[k],v)))
    summary=dict(legacy=old,forward={},expiry={},backward={},volume={},last_input={},last_flag={})
    raw={'later':[],'injuries':[]};hit_times=set()
    for horizon,compete in ((24,True),(48,True),(24,False),(48,False)):
        label=('first'if compete else'any')+str(horizon)
        forward=Counter();after=Counter()
        for t in accepted:
            k,step,window,expiry=follow(a,new,t,horizon,compete)
            forward[k]+=1
            if k=='hit':
                after[window]+=1
                if label=='first48':
                    require(t+step not in hit_times,'same injury attributed to multiple competing first actions')
                    hit_times.add(t+step)
            if details and label=='first48':raw['later'].append([t,k,step,window,expiry])
        require(sum(forward.values())==len(accepted)and sum(after.values())==forward['hit'],'later partition')
        summary['forward'][label]={k:forward[k]for k in FORWARD}
        summary['expiry'][label]={k:after[k]for k in EXPIRY}
    require(summary['forward']['first24']['hit']<=summary['forward']['first48']['hit']<=summary['forward']['any48']['hit'],'horizons')
    back=Counter();cost=Counter();misc=Counter();since=Counter();flags=Counter()
    def band(lag):
        return 'none_60' if lag is None else 'one_12'if lag<=12 else'thirteen_24'if lag<=24 else'twentyfive_48'if lag<=48 else'fortynine_60'
    for h,v in zip(inj,amount,strict=True):
        category,command,pose,attack,open0,hazard=backward(a,new,h)
        back[category]+=1;cost[category]+=float(v)
        if category!='boundary':
            since[band(command)]+=1;flags[band(pose)]+=1
            misc['attack']+=int(attack);misc['early_available']+=int(open0)
            misc['without_action_available']+=int(open0 and category=='early_ready')
            misc['hint']+=int(hazard);misc['available_hint_no_action']+=int(open0 and hazard and category=='early_ready')
            misc['after_defense_within12']+=int(pose is not None and pose<=12)
        if details:raw['injuries'].append([int(h),float(v),category,command,pose,attack,open0,hazard])
    require(sum(back.values())==len(inj)and sum(since.values())==sum(flags.values())==len(inj)-back['boundary'],'reverse partition')
    require(hit_times.issubset(set(inj)),'observed hit identity')
    summary.update(injuries=len(inj),gross=math.fsum(amount),backward={k:back[k]for k in BACK},
       volume={k:float(cost[k])for k in BACK},last_input=dict(since),last_flag=dict(flags),context=dict(misc))
    return (summary,raw)if details else summary
