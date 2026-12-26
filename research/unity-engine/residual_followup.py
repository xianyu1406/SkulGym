"""Separate agreement within an intervention, across interventions and actual completion."""
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path
import math,sys,json

def check(ok,msg):
    if not ok:raise ValueError(msg)

def score(data):
    samples=data['samples'];comparisons=data['comparisons']
    check(len(samples)==32 and len(comparisons)==48,'expected eight groups')
    by_case=defaultdict(list);seen=set()
    for r in samples:
        check(r['arm'] in ('off','center') and r['trace']not in seen,'treatment or duplicate')
        seen.add(r['trace'])
        check(0<=r['phase']<1 and type(r['frames'])is int and r['frames']>1 and
             r['frames']==r['callbacks']<=r['budget'],'invalid run')
        check(r['terminal']in ('death','budget')and (r['terminal']!='budget'or r['frames']==r['budget']),'extent')
        by_case[r['case']].append(r)
    check(len(by_case)==8 and all(len(z)==4 and [r['arm']for r in z]in
      (['off','center','center','off'],['center','off','off','center'])and len({r['budget']for r in z})==1 for z in by_case.values()),'allocation')
    index=set();groups=defaultdict(Counter);identical=[]
    for pair in comparisons:
        left,right=pair['pair'];c=pair['case'];n=pair['common']
        check((c,left,right)not in index and 0<=left<right<4 and c in by_case,'pair indices')
        index.add((c,left,right));a=by_case[c][left];b=by_case[c][right]
        check(pair['arms']==[a['arm'],b['arm']]and len(pair['arms'])==2,'role mismatch')
        check(0<=pair['common_schedule']<=n and n==min(a['frames'],b['frames'])-1,'last interval')
        check(0<=pair['step_differences_matched_schedule']<=min(pair['physics_changes'],pair['common_schedule'])and pair['physics_changes']<=n,'physics')
        key=a['arm']if a['arm']==b['arm']else'across';g=groups[key]
        g['pairs']+=1;g['step_diff']+=int(pair['physics_changes']>0)
        g['step_diff_same_schedule_prefix']+=int(pair['step_differences_matched_schedule']>0)
        g['same_schedule']+=int(pair['common_schedule']==n)
        m=pair['projection']
        check(m['common']==n+1,'command count')
        same=(m['command_changes']==m['projected_changes']==0 and not m['end']and
                a['frames']==b['frames'] and a['terminal']==b['terminal'])
        check(same==m['equivalent'],'projection reconstruction')
        if same:
            identical.append([c,key,a['terminal'],a['frames']])
            g['equal']+=1
            g['equal_completed']+=int(a['terminal']=='budget')
            g['equal_died']+=int(a['terminal']=='death')
        if m['other'].get('inputRepeat',0)>0:g['repeat_differences']+=1
    check(index=={(c,i,j)for c in by_case for i,j in combinations(range(4),2)},'missing pair')
    target=[r for r in samples if r['arm']=='center']
    return dict(trajectories=len(samples),frames=sum(r['frames']for r in samples),predicted=sum(r['frames']-1 for r in samples),
       maximum_error=max(abs(t['phase']-.5)for t in target),target_count=len(target),
       hits=sum(abs(t['phase']-.5)<=.0001 for t in target),equal_pairs=identical,
       by_role={arm:dict(deaths=sum(r['terminal']=='death'for r in samples if r['arm']==arm),
           frames=sum(r['frames']for r in samples if r['arm']==arm))for arm in ('off','center')},
       pairs={k:dict(v)for k,v in groups.items()})

def make(output):
    from engine_run import envroot,read,save,sha
    e=envroot('SKUL_EVIDENCE');ref=e/'核验/title_extend26_result.json';q=read(ref)
    plan=e/'work/title_extend26.json';s=read(plan)
    check(sha(plan)==q['source']and not q['pilot']and q['accurate']and q['controlled'],'version')
    samples=[];comparisons=[]
    for r in q['rows']:
        n=r['label'];slot=e/'实验'/n/'slot01'
        check(r['meter']==sha(slot/'meter-000.f64')and r['receipt']==sha(e/'work/title_extend26-receipts'/(n+'.json')),'evidence')
        budget=next(x['frames']for x in s['blocks']if x['index']==r['case'])
        samples.append(dict(case=r['case'],arm=r['arm'],trace=r['meter'],phase=r['phase'],frames=r['n'],
            budget=budget,terminal=r['metrics']['lanes'][0]['terminal'],callbacks=r['metrics']['callbacks']))
    payload=dict(schema='initial-phase/v1',samples=samples,comparisons=q['comparisons'],source=sha(ref),
           scope='A single target clock on an isolated title. Eight selected scenarios. Agreement can include two identical deaths; reaching an input cap is not a win.')
    summary=score(payload)
    check(summary['frames']==q['diagnostics']['total']and summary['hits']==q['diagnostics']['on_target'],'reconstruction')
    save(output,dict(payload,result=summary))
    print('verified',summary)

if __name__=='__main__':
    if sys.argv[1]=='build':make(Path(sys.argv[2]))
    else:
        p=json.loads(Path(sys.argv[1]).read_bytes())
        check(p['schema']=='initial-phase/v1'and p['result']==score(p),'summary')
        print('verified',p['result'])
