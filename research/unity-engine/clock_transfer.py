"""Portable variable-period timing evidence. No game code or simulator required."""
from __future__ import annotations
from variable_clock import predict,inspect
import sys,itertools,json,math,hashlib
from pathlib import Path
from collections import Counter,defaultdict

def must(ok,why):
    if not ok:raise ValueError(why)

def runs(points):
    return [[len(list(group)),*k]for k,group in itertools.groupby(points)]
def expand(profile):
    points=[];last=None
    for k,d0,d1,h,n in profile['rle']:
        must(type(k)is int and 0<k<=1200000-len(points) and type(n)is int and 0<=n<=512,'counts')
        must(all(type(v)in (int,float)and math.isfinite(v)for v in (d0,d1,h)),'finite times')
        must((d0,d1,h,n)!=last,'repeated interval code')
        last=(d0,d1,h,n);points.extend([last]*k)
    must(len(points)==profile['observations']-1 and bool(points),'unbracketed final input')
    return points
def score(profile):
    points=expand(profile);h=profile['period'];r=profile['initial']
    observations=[p[-1]for p in points]
    changed=[j for j,v in enumerate(points)if v[2]!=(points[j-1][2]if j else h)]
    exceptional=[j for j,q in enumerate(observations)if q!=1]
    status=dict(steps=len(points),changes=len(changed),nonunit=len(exceptional),physical=sum(observations))
    if not 0<=r<h or any(z[2]<=0 or z[0]<0 or z[1]<0 for z in points):
        status['excluded']='unsupported clock'
        return status
    for i,scale in enumerate(('native64','scaled32')):
        seq=[(z[i],z[2])for z in points];predicted=predict(r,h,seq)
        base=predict(0.,h,seq)
        outcome=inspect(r,h,seq,observations)
        status[scale]=dict(observed=outcome,initial0_errors=sum(a!=b for a,b in zip(base,observations)),
           zero_at_switch=sum(observations[j]!=base[j]for j in changed),residual_at_switch=sum(observations[j]!=predicted[j]for j in changed),
           zero_nonunit=sum(observations[j]!=base[j]for j in exceptional),residual_nonunit=sum(observations[j]!=predicted[j]for j in exceptional),
           unexpected_unit=sum(a!=b and b==1 for a,b in zip(predicted,observations)))
    return status
def totals(examples):
    out=defaultdict(Counter);ids=set()
    for p in examples:
        q=score(p);key=p['split']
        must(p['digest']not in ids,'reused evidence');ids.add(p['digest'])
        v=out[key];v['traces']+=1;v['all_updates']+=p['observations']
        if 'excluded'in q:v['excluded']+=1;continue
        v['covered']+=q['steps'];v['period_changes']+=q['changes'];v['nonunit']+=q['nonunit'];v['physical']+=q['physical']
        for scale in ('native64','scaled32'):
            m=q[scale];d=m['observed']
            v[scale+'_forward_mismatch']+=d['mismatch']
            v[scale+'_exact']+=int(d['mismatch']==0)
            v[scale+'_consistent_start']+=int(d['verdict']=='supported')
            v[scale+'_boundary']+=int(d['verdict']=='boundary')
            v[scale+'_zero_origin_mismatch']+=m['initial0_errors']
            v[scale+'_zero_nonunit_missed']+=m['zero_nonunit']
            v[scale+'_nonunit_missed']+=m['residual_nonunit']
            v[scale+'_zero_switch_mismatch']+=m['zero_at_switch']
            v[scale+'_switch_mismatch']+=m['residual_at_switch']
    return {k:dict(x)for k,x in out.items()}

def build(groups,destination):
    from evidence import Trace
    from engine_run import sha,save,read,envroot
    import numpy as np
    e=envroot('SKUL_EVIDENCE');examples=[];proof=[]
    for split,name in groups:
        p=e/'核验'/(name+'.json');q=read(p);must(q['complete_receipts'],'unfinished')
        proof.append(sha(p))
        for row in q['rows']:
            h=e/'实验'/row['label']/'slot01';t=Trace(h)
            must(sha(h/'meter-000.f64')==row['evidence'],'source')
            increments=np.diff(t('time64')).tolist();dt=t('delta')[1:].tolist();dur=t('fixedDt')[1:].tolist()
            steps=(t('fixedNext')-t('fixed'))[:-1].astype(int).tolist()
            points=list(zip(increments,dt,dur,steps))
            item=dict(split=split,scenario=row['case'],intervention=row['arm'],initial=float(t('time64')[0]-t('fixed64')[0]),
                     period=float(t('fixedDt')[0]),digest=row['evidence'],observations=t.num,rle=runs(points))
            z=score(item);must(points==expand(item),'lossless export')
            must(('excluded'in row)==('excluded'in z),'same exclusions')
            if 'excluded'not in row:
                must(z['native64']['observed']=={k:v for k,v in row['native64'].items()if k!='at_switches'}and
                    z['scaled32']['observed']=={k:v for k,v in row['scaled32'].items()if k!='at_switches'},'independent estimate')
            examples.append(item)
    save(destination,dict(schema='clock-exposure/1',sources=proof,method=sha(Path(__file__).with_name('variable_clock.py')),
       examples=examples,expected=totals(examples),
       scope='Same historical inputs, not a holdout on fresh gameplay. Timings are already observed. Zero origin is an arithmetic sensitivity comparison only.'))
def verify(file):
    s=json.loads(Path(file).read_bytes());must(s['schema']=='clock-exposure/1','schema')
    v=totals(s['examples'])
    must(v==s['expected']and s['method']==hashlib.sha256(Path(__file__).with_name('variable_clock.py').read_bytes()).hexdigest(),'reproduction')
    for k,z in v.items():print(k,z)
    return v
if __name__=='__main__':verify(sys.argv[1])
