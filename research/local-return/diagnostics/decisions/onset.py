"""Measure observable divergence before treatment onset on common initial conditions.
This is a passive diagnostic. It does not align trajectories after an action diverges.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
import sys,struct,math,hashlib,gzip,json
import numpy as np
from pathlib import Path
from zipfile import ZipFile
from statistics import median
from collections import Counter
from rep_metrics import wilson
def require(ok,msg):
    if not ok:raise ValueError(msg)
def first(idx):
    q=np.flatnonzero(idx);return int(q[0])if len(q)else None
def lower(*args):
    values=[v for v in args if v is not None]
    return min(values)if values else None
def before(t,u):return t is not None and (u is None or t<u)
def prior_grant(gates,t):
    if t is None:return None
    f=np.flatnonzero(gates[:t]==3)
    return int(f[-1])if len(f)else None
def compare(a,b,threshold=209,use_bit=2048):
    """Generic interface for a pair of aligned action prefixes.
    state is [tick,channel]. Others are equal-length vectors.
    gate codes: 0 unknown/no request, 1 local lock, 2 wall lock, 3 allowed.
    """
    fields=('state','command','gate','ms','any_call','forecast','veto')
    for s in (a,b):
        size=len(s['command'])
        require(size>0 and s['state'].ndim==2 and s['state'].shape[1]>0,'empty prefix')
        require(all(len(s[k])==size and np.isfinite(s[k]).all()and s[k].ndim==(2 if k=='state'else 1)for k in fields),'timing shape')
        require((np.diff(s['ms'])>=0).all() and np.isin(s['gate'],[0,1,2,3]).all(),'clock or branch')
        require((s['command']>=0).all()and np.array_equal(s['command'],s['command'].astype('i8')),'invalid commands')
        require(all(np.isin(s[k],[0,1]).all()for k in ('any_call','forecast','veto')),'binary signals')
        require((s['forecast']<=s['any_call']).all(),'forecast outside calls')
    require(a['state'].shape[1]==b['state'].shape[1],'state projection')
    n=min(len(a['command']),len(b['command']))
    t=first(a['command'][:n]!=b['command'][:n])
    branch=first(a['gate'][:n]!=b['gate'][:n])
    changed=first(np.any(a['state'][:n]!=b['state'][:n],axis=1))
    signals={k:lower(first(a[k][:n]),first(b[k][:n]))for k in ('any_call','forecast','veto')}
    flags={k:before(t,u)for k,u in signals.items()}
    state_equal=t is not None and (changed is None or changed>t)
    g=[int(m['gate'][t])for m in (a,b)] if t is not None else []
    keys=[int(m['command'][t])for m in (a,b)] if t is not None else []
    diff=keys[0]^keys[1]if keys else None
    old=[prior_grant(m['gate'],t)for m in (a,b)]
    interval=[float(m['ms'][t]-m['ms'][u])if u is not None else None for m,u in zip((a,b),old)]
    wall=set(g)=={2,3}
    aligned=wall and all(bool(v&use_bit)==(q==3)for v,q in zip(keys,g))
    prior=old[0]is not None and old[0]==old[1]
    exclusive=diff==use_bit
    strict=aligned and prior and exclusive and state_equal
    support=None
    if wall and prior:
        support=all((dt>=threshold)==(code==3)for dt,code in zip(interval,g))
    fields_changed=[] if changed is None else [int(v) for v in np.flatnonzero(a['state'][changed]!=b['state'][changed])]
    return dict(overlap=n,first=t,first_observation=changed,channels=fields_changed,first_gate_difference=branch,
         state_equal=state_equal,gate=g,commands=keys,xor=diff,wall_rejection=wall,aligned=aligned,
         prior_accepted=old,interval_ms=interval,strict_wall=strict,threshold_match=support,lower=signals,
         early=flags,no_command_gap=t is None,wall_before_network=strict and flags['any_call'])
def load_projection(file,cfg):
    with ZipFile(file) as f:
        meta=json.loads(f.read('planmeta.json'));r=json.loads(f.read('receipt.json'))
        require(meta['mask']==31 and r['verified']and meta['format']==1,'core arm')
        n=min(r['inputs'],cfg['cap'])
        columns=meta['columns'].split()
        require(meta['width']==len(set(columns))==len(columns),'header')
        with gzip.GzipFile(fileobj=f.open('ledger.bin.gz'))as fp:
            data=fp.read(n*len(columns)*4)
        v=np.frombuffer(data,'<f4').reshape(n,-1)
        require(v.shape[1]==len(columns)and np.isfinite(v).all(),'missing values')
        def col(k):return v[:,columns.index(k)]
        require(np.array_equal(col('frame'),np.arange(n)),'clock')
        with f.open('actions.bin') as g:act=np.frombuffer(g.read(4*n),'<i4')
        require(np.array_equal(act,col('sent')),'input tape')
    calls=sum(col('n'+k)for k in ('Risk','Forecast','Guard','Impact','Transit'))
    proj=dict(state=v[:,[columns.index(k)for k in cfg['columns']]],command=act,ms=col('wallMs'),gate=col('useGate'),
             any_call=calls>0,forecast=col('nForecast')>0,veto=col('veto')>0)
    return dict(cell=meta['cell'],case=r['case'],scenario=r['scenario'],program=r['policy'],tape=r['tape'],
                n=n,frames=r['inputs'],first_call=first(proj['any_call']),real_lock_count=int((proj['gate']==2).sum())),proj
def aggregate(rows):
    if not rows:return {'n':0}
    def n(k):return sum(bool(z[k])for z in rows)
    def share(k):return sum(z['early'][k]for z in rows)
    def med(k):
        v=[z[k]for z in rows if z[k]is not None]
        return median(v)if v else None
    return dict(n=len(rows),early=share('any_call'),early_interval=wilson(share('any_call'),len(rows)),early_forecast=share('forecast'),
        early_veto=share('veto'),none=n('no_command_gap'),recorded_equal=n('state_equal'),wall_at_split=n('wall_rejection'),
        strict=n('strict_wall'),strict_before=n('wall_before_network'),wall_agree=sum(z['strict_wall']and z['threshold_match']for z in rows),
        gap_median=med('first'),state_median=med('first_observation'),channels=dict(Counter(k for q in rows for k in q['fields'])),
        first_gate_median=med('first_gate_difference'))
def tests():
    def fresh():
        z={k:np.zeros(9,dtype=np.int32)for k in ('command','gate','any_call','forecast','veto')}
        z.update(state=np.zeros((9,2),'f4'),ms=np.arange(9)*51.)
        z['command'][0]=2048;z['gate'][0]=3;z['any_call'][6]=1
        return z
    a,b=fresh(),fresh()
    assert compare(a,b)['no_command_gap']
    a['gate'][4]=2;b['gate'][4]=3;b['ms'][4:]+=7;b['command'][4]=2048
    item=compare(a,b);assert item['first']==4 and item['strict_wall']and item['threshold_match']and item['wall_before_network']
    b['state'][4,0]=1;assert not compare(a,b)['strict_wall']
    b['state'][4,0]=0;b['state'][5,0]=1;assert compare(a,b)['strict_wall']
    a['any_call'][4]=1;assert not compare(a,b)['early']['any_call']
    b['gate'][1]=3;assert not compare(a,b)['strict_wall']
    b['gate'][1]=0;b['command'][4]=2049;assert not compare(a,b)['strict_wall']
    b['command'][4]=2048;a['command'][4]=0;b['ms'][4]=206;assert compare(a,b)['threshold_match']is False
    b['ms'][5]=0
    try:compare(a,b)
    except ValueError:pass
    else:raise AssertionError('reversal accepted')
    print('PASS prefix uncertainty, same-tick onset, delayed observation, unknown action and real-clock gates')
if __name__=='__main__':tests()
