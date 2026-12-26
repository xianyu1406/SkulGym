"""Portable concurrency ledger for closed-loop agents. No engine, NumPy or game files.

A measurement is a complete group of independent game processes. Rates are
ratios of the total controls to the sum of their wall-clock windows. An
active interval is the union span, not the sum of client durations. Percentile
columns are means over replications of their per-group percentiles.
"""
from __future__ import annotations
import math,json,sys,statistics,hashlib
from collections import defaultdict
from pathlib import Path
from cohort_contract import combine,Segment

SCHEMA='independent-actors/v1'
def require(ok,reason):
    if not ok:raise ValueError(reason)
def positive(x):return type(x)in(float,int) and math.isfinite(x)and x>0
def identity(s,n=64):return isinstance(s,str)and len(s)==n and all(c in '0123456789abcdef'for c in s)
def data_at_group(r):
    require(type(r['width'])is int and r['width']>0 and r['width']==len(r['lanes']),'width')
    require(identity(r['proof']) and r['comparable'] is True and r['source_actors'] is True,'unapproved group')
    profile=r['applied']
    require(profile['width']==r['width']and type(profile['depth'])is int and 1<=profile['depth']<=r['width']and
            math.isfinite(profile['gap'])and profile['gap']>=0 and bool(profile['placement']),'deployment')
    require(r['minima']and all(positive(a)for a in r['minima'].values()),'host')
    pct=r['percentiles']
    require(all(positive(pct[k])for k in ('mean','p95','p99'))and pct['p99']>=pct['p95'],'latency')
    require(positive(r['group_private'])and positive(r['peak']),'memory')
    segments=[];actions=set();records=set();hints=0;cpus=0;work=set()
    for z in r['lanes']:
        require(z['verified'] is True and z['fixed']==z['n']and z['terminal']=='budget'and
            type(z['samples_with_forecasts'])is int and 0<=z['samples_with_forecasts']<=z['n'],'partial input')
        require(positive(z['cpu']) and identity(z['actions'])and identity(z['frame_log']),'process')
        hints+=z['samples_with_forecasts'];cpus+=z['cpu']
        actions.add(z['actions']);records.add(z['frame_log']);work.add((z['n'],z['observed'],z['samples_with_forecasts']))
        segments.append(Segment(z['slot'],z['start'],z['end'],z['n'],z['observed'],z['terminal']))
    require(len(work)==len(actions)==1 and len(records)==r['width'],'revision or duplicate')
    require(min(k.start for k in segments)==0,'relative start')
    q=combine(segments,inclusive=r['inclusive'],dispatch=r['dispatch'],expected_width=r['width'])
    require(q['overlap']>0 and r['frames']==q['controls']and hints==r['forecast'],'coverage')
    for k,a in [('active','active'),('rate','control_hz'),('cold','inclusive_hz'),('overlap','overlap')]:
        require(math.isclose(r[k],q[a],rel_tol=1e-10),k)
    require(math.isclose(cpus*10000/q['controls'],r['cpu'],rel_tol=1e-10),'cpu')
    return dict(active=q['active'],combat=q['usable'],frames=q['controls'],cost=cpus,
        all_active=q['occupancy'][-1],occupied=sum(i*v for i,v in enumerate(q['occupancy'])),
        key=(*next(iter(work)),next(iter(actions))),evidence=records)
def compare_groups(rows,replicas=2):
    require(type(replicas)is int and replicas>=1 and rows,'work')
    groups=defaultdict(list);keys={};profiles={};seen=set();proofs=set()
    for row in rows:
        case=row['case'];n=row['width']
        require(isinstance(case,str)and case and row['proof']not in proofs,'identity')
        q=data_at_group(row)
        require(not (q['evidence']&seen),'reused actor')
        require(keys.setdefault(case,q['key'])==q['key'],'different policy trajectory')
        require(profiles.setdefault(n,row['applied'])==row['applied'],'configuration drift')
        proofs.add(row['proof']);seen.update(q['evidence']);groups[case,n].append((row,q))
    require(sorted(profiles)==list(range(1,max(profiles)+1)),'incomplete width')
    tables={}
    for c in sorted(keys):
        t=tables[c]={}
        for n in sorted(profiles):
            cohort=groups[c,n]
            require(len(cohort)==replicas,'unbalanced design')
            r=[a for a,_ in cohort];z=[b for _,b in cohort]
            frames=sum(a['frames']for a in z);active=sum(a['active']for a in z)
            hz=frames/active;cold=frames/sum(a['inclusive']for a in r)
            rate0=t['1']['active']if n!=1 else hz
            prev=t[str(n-1)]if n!=1 else dict(active=hz,cold=cold)
            t[str(n)]=dict(clients=n*replicas,controls=frames,active=hz,cold=cold,
               dispatch=frames/sum(a['dispatch']for a in r),exposed=sum(a['combat']for a in z)/active,
               forecast_frames=sum(a['forecast']for a in r),scaling=hz/rate0,efficiency=hz/(rate0*n),
               marginal=hz/prev['active']-1,cold_marginal=cold/prev['cold']-1,
               cpu=sum(a['cost']for a in z)*10000/frames,all_active=sum(a['all_active']for a in z)/active,
               concurrency=sum(a['occupied']for a in z)/active,peak=max(a['peak']for a in r),
               peak_together=max(a['group_private']for a in r),low_hz=min(a['rate']for a in r),high_hz=max(a['rate']for a in r),
               minima={k:min(a['minima'][k]for a in r)for k in r[0]['minima']},
               **{k:statistics.mean(a['percentiles'][k]for a in r)for k in ('mean','p95','p99')})
    return dict(tables=tables,replicas=replicas,groups=len(rows),clients=len(seen),frames=sum(a['frames']for a in rows),
        active_seconds=sum(a['active']for a in rows),including_start=sum(a['inclusive']for a in rows),
        cpu_seconds=sum(z['cpu']for a in rows for z in a['lanes']),forecasts=sum(a['forecast']for a in rows))
def evaluate(doc):
    require(doc['schema']==SCHEMA and identity(doc['player'],40) and identity(doc['program']),'release')
    require(len(doc['sources'])==len(set(doc['sources']))>=1 and all(identity(x)for x in doc['sources']),'inputs')
    got=compare_groups(doc['groups'],doc['replicas'])
    require(got==doc['summary'],'recompute')
    return got
if __name__=='__main__':
    data=evaluate(json.loads(Path(sys.argv[1]).read_bytes()))
    print('independent processes',data['clients'],'controls',data['frames'],'replicas',data['replicas'])
    for case,table in data['tables'].items():
        for n,t in table.items():
            print(case,n,'active %.1f including start %.1f exposed %.1f efficiency %.1f%% CPU/10k %.2fs peak %.1f MiB'%
                 (t['active'],t['cold'],t['exposed'],100*t['efficiency'],t['cpu'],t['peak_together']))
