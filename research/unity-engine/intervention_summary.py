"""Reconstruct observed button interventions. No model, game, RNG state or action tape needed."""
from __future__ import annotations
from pathlib import Path
from dash_question import contrasts,LEVELS
import sys,json,math

def ensure(condition,text):
    if not condition:raise ValueError(text)
def grouped(proof):
    ensure(proof['schema']=='fixed-response/1','schema')
    seen=set();raw=0;findings={}
    def record(x):
        nonlocal raw
        ensure(x['sample']not in seen and x['covered']==x['n']==x['callback'] and x['n']>0
           and x['valid']is True and not x['alerts'] and not x['page'],'unique verified run')
        seen.add(x['sample']);raw+=x['n']
    for name,example in proof['examples'].items():
        obs=example['availability'];actions=example['arms'];design=example['selection']
        ensure(len(example['witness'])==2 and set(LEVELS)==set(actions),'initial profile')
        for x in example['witness']:record(x)
        hits=obs['events'];ensure(0<len(hits) and hits[0]['hit']==design['event'],'selected first counter event')
        ensure(all(t['ranges']['9']['can']<=t['ranges']['9']['n']==9 and
               t['ranges']['1']['can']<=t['ranges']['9']['can']<=t['ranges']['21']['can']for t in hits),'eligibility')
        for role,rows in actions.items():
            ensure(len(rows)==2 and example['same'][role]is True,'repeats')
            for x in rows:
                record(x)
                until={'original':design['end'],'release':design['earlier'],'extra':design['later'],'move':design['earlier']}[role]
                ensure(x['prefix']==until and x['n']==design['end'] and x['early']['at']==design['earlier'] and
                   x['late']['at']==design['later'] and x['early']['edge']==(role in ('original','extra'))and
                   x['late']['edge']==(role in ('move','extra')),'controls')
                for field in ('early','late','windows'):
                    ensure(x[field]==rows[0][field],'observed differences')
                for window in ('60','180'):
                    w=x['windows'][window]
                    ensure(all(math.isfinite(w[k]) for k in ('damage','taken','hp','kills')),'measurement')
        z={time:{k:contrasts({a:x[0]['windows'][time][k]for a,x in actions.items()}) for k in ('taken','damage','hp','kills')}
           for time in ('60','180')}
        ensure(z==example['effects'],'recompute contrasts')
        findings[name]=dict(unique_events=len(hits),not_available_last_nine=sum(t['ranges']['9']['can']==0 for t in hits),
             simultaneous_attacks=example['unmodified']['during_evasion'],counter_events_on_evasion=example['unmodified']['loss_during_evasion'],
             early_age_range=[min(t['age']for t in hits),max(t['age']for t in hits)],
             changed_early_press=z['60']['taken']['move'],outgoing_change=z['60']['damage']['move'],
             new_press_succeeded=actions['move'][0]['late']['active_later'],full=z)
    more=proof['supplement'];ensure(len(more)==1,'declared supplemental case')
    for case,s in more.items():
        ensure(case in findings and set(s)=={'unchanged','no_attack','shifted','shifted_no_attack'},'late experiment')
        outcome={}
        for k,series in s.items():
            ensure(len(series)==2,'repeats')
            for t in series:
                record(t);ensure(t['signals']==series[0]['signals']and t['outcome']==series[0]['outcome'],'replicate disagreement')
                before,during,after=t['signals']
                ensure(during['interval']==0 and after['interval']==1 and
                    bool(during['command']&64)==(not k.endswith('no_attack')),'attack state')
            outcome[k]=dict(immediate=t['outcome']['immediate']['taken'],damage180=t['outcome']['at_180']['damage'],
                         taken180=t['outcome']['at_180']['taken'],pre=during['evading'],post=after['evading'])
        findings[case]['followup']=outcome
    return dict(processes=len(seen),native_updates=raw,findings=findings)

def build(path):
    from action_availability import decode,Trace
    from engine_run import read,save,sha,envroot
    e=envroot('SKUL_EVIDENCE');z=e/'核验'
    inputs={name:z/(name+'.json')for name in ('actor_controls27_result','dash_first27_result','attack_test27_result')}
    a,b,c=(read(f)for f in inputs.values())
    ensure(a['all_matched']and all(u['usable']for u in b['analysis'].values())and
          all(u['verified']for u in c['report'].values()),'registered eligibility')
    def proof(m,valid,prefix):
        lane=m['lanes'][0]
        ensure(sha(e/'实验'/m['label']/'slot01/meter-000.f64')==lane['meter'],'measurement')
        return dict(sample=lane['meter'],n=m['inputs'],covered=lane['frames'],callback=m['callbacks'],alerts=m['alarms'],
                page=m['page_growth'],valid=valid,prefix=prefix)
    studies={}
    for name,v in a['evidence'].items():
        t=Trace(e/'实验'/v['native'][0]['run']['label']/'slot01');w=decode(t)
        import numpy as np
        atk=(t('mask').astype(int)&64)!=0;shield=w['evading']>0;loss=np.diff(t('taken'),prepend=0)>0
        observed=dict(during_evasion=int(np.count_nonzero(atk&shield)),loss_during_evasion=int(np.count_nonzero(loss&shield)))
        witness=[proof(k['run'],k['reference']['equivalent'],k['reference']['common'])for k in v['native']]
        ex=b['analysis'][name];arms={}
        for label,items in ex['trials'].items():
            arms[label]=[dict(**proof(k['metrics'],k['prefix']['eligible'],k['prefix']['n']),windows=k['windows'],early=k['first'],late=k['later'])for k in items]
        studies[name]=dict(selection=ex['design'],availability=v['windows'],witness=witness,unmodified=observed,
              arms=arms,same={k:x['ok']for k,x in ex['replication'].items()},effects=ex['effects'])
    other={}
    for name,v in c['report'].items():
        other[name]={key:[dict(**proof(t['measure'],t['ok'],t['pre']['n']),signals=t['trajectory'][:3],
                     outcome={u:t[u]for u in ('immediate','at_60','at_180')})for t in group]for key,group in v['conditions'].items()}
    base=dict(schema='fixed-response/1',sources={k:sha(v)for k,v in inputs.items()},examples=studies,supplement=other,
        scope='Two reused starting scenes, conditional on a known hit, with fixed post-intervention actions. No autonomous rollout or statistical win-rate inference from these branches.')
    save(path,dict(base,summary=grouped(base)))
if __name__=='__main__':
    if sys.argv[1]=='build':build(Path(sys.argv[2]))
    else:
        payload=json.loads(Path(sys.argv[1]).read_bytes());s=grouped(payload)
        ensure(s==payload['summary'],'result mismatch')
        print('VERIFIED',s['processes'],s['native_updates'])
        for key,v in s['findings'].items():print(key,v['unique_events'],v['not_available_last_nine'],v['changed_early_press'],v['outgoing_change'])
