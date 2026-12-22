"""Publish only timing channels and callback counts for portable offline validation.
No game binary, player save, input action, learned parameter or personal path.
"""
from __future__ import annotations
from pathlib import Path
from itertools import combinations
from collections import Counter
import json,math,sys,hashlib,struct
from phase_gate import feasible,status

def calculate(root,names=('phasecheck01','title_phase01')):
    from engine_run import read,sha
    from clock_phase import sample
    from time_review import Trace,paired
    schedule={};data=[];pairs=[]
    for name in names:
        q=read(root/'work'/(name+'.json'))
        registered={}
        for job in q['jobs']:
            d=root/'实验'/job[0];path=Path(job[job.index('--tape')+1]).with_suffix('.times')
            label=path.parent.name
            if label not in schedule:
                raw=path.read_bytes();head,n,delay=struct.unpack_from('<iii',raw)
                assert head==0x42545053 and len(raw)==12+n*12
                if name=='newphase01':
                    assert n==1680 and delay in (0,60)
                else:assert n==2400 and delay==0
                schedule[label]=[dt for dt,a,b in struct.iter_unpack('<3f',raw[12:])]
            assert schedule[label]==[dt for dt,a,b in struct.iter_unpack('<3f',path.read_bytes()[12:])]
            q0,actual,predicted=sample(path,d)
            logged=Trace(d/'slot01')
            assert all(v==1 for v in logged('speed'))
            assert logged.layout['random']
            cfg=logged.spec['options']['extra']
            row=dict(id=d.name,tape=label,cohort=name,condition=cfg.get('LAB_TITLE_PHASE',cfg.get('LAB_TRACE_RATE')),
                t0=q0['phase_s'],period=q0['fixed_s'],n=q0['inputs'],
                exceptions=[[idx,int(k)]for idx,k in enumerate(actual)if k!=1],
                active=logged.end['rate'],primary=sha(logged.slot/'meter-000.f64'))
            data.append(row);registered.setdefault(label,[]).append(logged)
        for label,seq in registered.items():
            for a,b in combinations(seq,2):
                diff=paired(a,b)
                assert not diff['commands']['mask']['changed']
                pairs.append(dict(a=a.slot.parent.name,b=b.slot.parent.name,first_core=diff['observations']['first'],
                    divergences={k:t['changed']for k,t in diff['groups'].items()},terminal_equal=diff['terminal_equal']))
    return dict(dt=schedule,runs=data,pairs=pairs)

def recompute(doc):
    observed={};summary={}
    for r in doc['runs']:
        dt=doc['dt'][r['tape']];n=r['n']
        if not (n==len(dt)and n>0 and all(0<v<.25 for v in dt)):raise ValueError('duration domain')
        step=r['period'];residual=r['t0']%step
        sampled=[1]*n
        for j,x in r['exceptions']:
            if not(0<=j<n and x>=0 and x!=1 and sampled[j]==1):raise ValueError('invalid observed step')
            sampled[j]=x
        external=dt[1:]+dt[-1:]
        # Raw observation at t belongs to the preceding interval. The recorded
        # clock writer supplies t+1 to the next transition, retaining the final
        # measured interval for the end boundary.
        span=feasible(residual,step,external)
        informed=[];naive=[];u=0.;prev=current=0
        for v in external:
            u+=v
            updated=math.floor((residual+u)/step);plain=math.floor(u/step)
            informed.append(updated-current);naive.append(plain-prev)
            prev=plain;current=updated
        counts=summary.setdefault(r['cohort'],Counter())
        counts['inputs']+=n;counts['runs']+=1
        counts['with_residual_errors']+=sum(x!=y for x,y in zip(sampled,informed))
        counts['zero_residual_errors']+=sum(x!=y for x,y in zip(sampled,naive))
        observed[r['id']]=(sampled,span,residual,step,r['cohort'],r['tape'])
    seen=set()
    for pair in doc['pairs']:
        a,b=pair['a'],pair['b']
        if a==b or frozenset((a,b))in seen:raise ValueError('duplicate comparison')
        seen.add(frozenset((a,b)))
        x,span,_,h,key,source=observed[a]
        y,_,candidate,h2,key2,source2=observed[b]
        if h!=h2 or key!=key2 or source!=source2:raise ValueError('clock identity mismatch')
        actual=sum(i!=j for i,j in zip(x,y,strict=True));counts=summary[key]
        if actual!=pair['divergences']['physics']:raise ValueError('counter mismatch')
        answer=status(candidate,h,span)
        counts['pairs']+=1;counts['actual_difference']+=int(actual>0);counts[answer]+=1
        counts['wrong_allow']+=int(answer=='compatible'and actual>0)
        counts['wrong_reject']+=int(answer=='different'and actual==0)
        counts['same_projection']+=int(pair['first_core']is None)
        counts['different_world_despite_equal_counts']+=int(actual==0 and pair['first_core']is not None)
    for k,v in summary.items():print(k,dict(v))
    return summary
if __name__=='__main__':
    if len(sys.argv)>1 and sys.argv[1]=='collect':
        from engine_run import save,envroot
        base=envroot('SKUL_EVIDENCE');out=calculate(base)
        result=recompute(out)
        save(base/'核验/clock-intervals.json',out)
        save(base/'核验/phase-summary.json',result)
    else:
        data=json.loads((Path(__file__).parent/'data/clock-intervals.json').read_bytes())
        facts=recompute(data)
        if facts['phasecheck01']['inputs']!=19200 or facts['title_phase01']['inputs']!=28800:raise ValueError('incomplete trial')
        supplemental=Path(__file__).parent/'data/clock-other-scenes.json'
        general=recompute(json.loads(supplemental.read_bytes()))
        if general['newphase01']['inputs']!=26880:raise ValueError('independent scene coverage')
        print('PASS independent reconstruction of callback counts and clock-window classification')
