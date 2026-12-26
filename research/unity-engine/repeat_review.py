"""Explain input-hold disagreements in an already sealed set. No exclusions are reversed.
A conditional prediction is not an observed replay, and cannot qualify a branch.
"""
from engine_run import *
from collections import Counter
from time_review import Trace,table
from repeat_contract import HeldClock,uniform_clock
from decision_pass import strict_int
from press_contract import single
import numpy as np

def predict(t,start,precision='last',inclusive=True,details=None):
    clock=HeldClock(keys=18,first=.8,interval=.1,precision='binary32',inclusive=inclusive)
    counts=Counter();predictions=[];first=None
    a,b,c=[strict_int(t(k)).tolist() for k in ['inputLast','held','inputRepeat']]
    for i,(p,h,r)in enumerate(zip(a,b,c,strict=True)):
        now=uniform_clock(start,i,60,precision)
        x=clock.step(now,p,h,r)
        if details:details(i,clock,now,x)
        counts['held']+=h.bit_count();counts['repeated']+=r.bit_count()
        counts['predicted']+=x.predicted.bit_count();counts['unknown']+=x.unknown.bit_count()
        counts['at_deadline']+=x.equal.bit_count();counts['conflicts']+=x.discrepancy.bit_count()
        if x.discrepancy and first is None:first=i
        predictions.append(x.predicted)
    return dict(first=first,counts=counts),np.asarray(predictions,dtype='<i4')

def epoch(t):
    p=t.slot/'epoch-000.tsv';v=table(p)
    must(v['frames']==t.num and v['previous']==0 and t.spec['options']['extra']['LAB_CLOCK']=='simulation','clock')
    return (float(v['managedStart']),float(v['unscaledStart']),sha(p))
def problems(a,n):
    fields={k:v for k,v in a['post'].items()if v is not None and v<n}
    return dict(before=a['first_prior'],after=fields)
def exclusively_repeat(results,roles):
    if not results['issues']:return 'passed'
    if any(not v.endswith(('/prefix','/replica'))for v in results['issues']):return 'not_comparable'
    rows=[]
    for k,r in results['runs'].items():
        a=r['comparison'];rows.append(problems(a,a['n']-int(roles[k]!='idle')))
    for a in results['pairs'].values():rows.append(problems(a,a['n']))
    if any(r['before']is not None or set(r['after'])-{'inputRepeat'}for r in rows):return 'multiple_or_other'
    return 'only_repeat'if any('inputRepeat'in x['after']for x in rows)else'unresolved'
def summarize(tag,report,out):
    e=envroot('SKUL_EVIDENCE');root=e/'实验';spec=e/'work'/(slug(tag)+'.json');prior=e/'核验'/(slug(report)+'.json')
    a=read(prior);s=read(spec);must(a['protocol']==sha(spec)and not s['missing'],'incomplete blocks')
    scores={};targets=Counter();by_method={};case_counts=Counter();pairs=[];observed={}
    def check(f,x,source=None):
        t=Trace(root/f/'slot01')
        must(sha(t.slot/'meter-000.f64')==x['meter']and t.num==x['inputs'],'same measurement')
        real,other,digest=epoch(t)
        models=dict(primary=(real,'last',True),intermediate=(real,'each',True),alternate_clock=(other,'last',True),strict=(real,'last',False))
        q=observed[f]=dict(start=real,other=other,source=x['meter'],time=digest,frames=t.num,methods={})
        for name,cfg in models.items():
            z,ms=predict(t,*cfg)
            q['methods'][name]=z
            entry=by_method.setdefault(name,Counter())
            entry.update(z['counts']);entry.update(files=1,inputs=t.num,files_with_disagreements=int(z['counts']['conflicts']>0))
        if source is not None:
            v,m=predict(t,source)
            return t,real,m
        return t,real,None
    for key,r in a['results'].items():
        category=exclusively_repeat(r,s['roles']);case_counts[category]+=1
        origin=a['selection'][key]
        master,start,_=check(origin['label'],origin['proof'])
        counts=Counter()
        for name,b in r['runs'].items():
            action=s['roles'][name];u,local,alt=check(name,b,start)
            before=b['comparison'];n=before['n']-int(action!='idle')
            must(0<n<=master.num and n<=u.num,'prefix count')
            same=(np.array_equal(u('inputLast')[:n],master('inputLast')[:n])and
                  np.array_equal(u('held')[:n],master('held')[:n]))
            old=strict_int(master('inputRepeat')[:n]);new=strict_int(u('inputRepeat')[:n])
            i=np.flatnonzero(old!=new);j=np.flatnonzero(old!=alt[:n])
            first=before['post']['inputRepeat']
            must((first if first is not None and first<n else None)==(int(i[0])if len(i)else None),'same event')
            v=dict(case=key,tag=name,source=origin['label'],role=action,controls=n,common=same,start=local,reference=start,
                   first=int(i[0])if len(i)else None,different=len(i),hypothetical=len(j),field=before['first_prior'])
            pairs.append(v)
            counts.update(tested=1,common=int(same),mismatch=int(len(i)>0),different=len(i),alternative=len(j))
        scores[key]=dict(category=category,counts=counts)
        targets.update(counts)
    z=by_method['primary']
    must(z['files']==len(a['selection'])+len(s['jobs'])==len(observed),'coverage')
    save(e/'核验'/(slug(out)+'.json'),dict(code={k:sha(here/k)for k in ('repeat_review.py','repeat_contract.py','press_contract.py')},
        source=sha(prior),protocol=sha(spec),case_counts=case_counts,methods=by_method,prefix=targets,details=scores,comparisons=pairs,files=observed,
        scope='Diagnosis on existing observed transitions. Difference by tick. Arithmetic errors by key. Donor times are predictions only. The original gate and intervention results are unchanged.'))
    print('READ BACK',dict(case_counts),dict(targets))
    for k,v in by_method.items():print(k,dict(v))
    print('ONLY',[(k,v['counts'])for k,v in scores.items()if v['category']=='only_repeat'])
if __name__=='__main__':summarize(*sys.argv[1:4])
