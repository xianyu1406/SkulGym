"""Verify time-step differences from initial residuals without resampling or replacing game events."""
from engine_run import *
from evidence import Trace
from first_split import locate
from variable_clock import predict,region,verdict
from itertools import combinations
from collections import Counter,defaultdict
import numpy as np

def chronology(t):
    per=t('fixedDt')
    return dict(initial=float(t('time64')[0]-t('fixed64')[0]),period=float(per[0]),
        durations=list(zip(t('delta')[1:].tolist(),per[1:].tolist())),
        n=(t('fixedNext')-t('fixed'))[:-1].astype(int).tolist())
def replay(base,other):
    n=min(len(base['n']),len(other['n']));own=base['durations'][:n];them=other['durations'][:n]
    must(len(own)==len(them)==n and base['period']==other['period'],'period alignment')
    stop=next((j for j,(p,q)in enumerate(zip(own,them))if p!=q),n)
    start=base['initial'];second=other['initial'];h=base['period']
    before=base['n'][:stop];after=other['n'][:stop]
    unequal=next((i for i,(x,y)in enumerate(zip(before,after))if x!=y),None)
    result=dict(shared_schedule=stop,common=n,clock_changed=stop<n,observed_first=unequal)
    if not stop or not(0<=start<h and 0<=second<h)or any(v[0]<0 or v[1]<=0 for v in own[:stop]):
        result['ineligible']=True;return result
    ref=predict(start,h,own[:stop]);alternative=predict(second,h,own[:stop])
    mismatch=next((i for i,(x,y)in enumerate(zip(ref,alternative))if x!=y),None)
    interval=region(h,own[:stop],before)['interval']
    # Evaluate the second initial residual against the first run's observed time sequence.
    # This interval is only an offline cross-check, not an online control signal.
    status=verdict(second,h,interval)
    result.update(ineligible=False,predicted_first=mismatch,reference_fit=ref==before,other_fit=alternative==after,compatible=interval,
       other_verdict=status,pair_prediction_exact=mismatch==unequal and ref==before and alternative==after,
       measurement_supports=status==('different'if unequal is not None else 'supported'))
    return result
def report(groups,out):
    e=envroot('SKUL_EVIDENCE');data=[];stats=defaultdict(Counter);traces={};sources=[]
    for split,name in groups:
        file=e/'核验'/(slug(name)+'.json');q=read(file);sources.append(sha(file))
        for v in q['rows']:
            k=v['label'];f=e/'实验'/k/'slot01';must(sha(f/'meter-000.f64')==v['evidence'],'trace identity')
            traces.setdefault((split,v['case']),[]).append((v,Trace(f)))
    for (split,case),four in traces.items():
        must(len(four)==4,'design')
        for (i,(a,x)),(j,(b,y))in combinations(enumerate(four),2):
            sig=locate(x,y);u=chronology(x);v=chronology(y)
            proof=replay(u,v);opposite=replay(v,u);c=stats[split]
            must(proof['shared_schedule']==opposite['shared_schedule']and proof['observed_first']==opposite['observed_first'],'reciprocity')
            row=dict(split=split,case=case,pair=[i,j],same_condition=a['arm']==b['arm'],first_core=sig['first'],
                  first_fields=sig['where'],forward=proof,opposite=opposite)
            data.append(row);c['pairs']+=1;c['bracketed']+=proof['shared_schedule']
            c['same_complete_schedule']+=not proof['clock_changed']
            if proof['ineligible']:
                c['ineligible']+=1;continue
            c['eligible']+=1
            c['exact']+=proof['pair_prediction_exact']and opposite['pair_prediction_exact']
            c['both_classifications']+=proof['measurement_supports']and opposite['measurement_supports']
            c['uncertain']+='boundary'in (proof['other_verdict'],opposite['other_verdict'])
            if proof['observed_first']is not None:
                c['physics_different']+=1
                c['physics_predicted']+=proof['pair_prediction_exact']
                c['physics_was_first']+=sig['first']==proof['observed_first']and 'physics'in sig['where']
            if 'physics'in sig['where']:c['physics_initial']+=1
    save(e/'核验'/(slug(out)+'.json'),dict(analysis=sha(Path(__file__)),inputs=sources,pairs=data,summary=stats,
        scope='Replay and comparison of fixed-update counts on the shared measured clock prefix. Do not infer when a future slowdown will occur, or infer whole-game determinism. Pairs share observations.'))
    for k,v in stats.items():print(k,dict(v))
if __name__=='__main__':report([('discovery','residual26_review'),('additional','residual_extension26')],sys.argv[1])
