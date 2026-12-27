"""Locate divergence within a control interval. No generation or state substitution."""
from engine_run import *
from random_phase import clock,mismatch,knobs,inspect_one,draws
from repeat_prefix import confirm_jobs
from engine_only_review import projection
from collections import defaultdict,Counter
from itertools import combinations
import csv
APP='edgephase26'
ORDER=('tree',)+('late',)*6+('tree',)

def locked():
    e,f,study,ref=confirm_jobs('prefix_source27')
    d=envroot('SKUL_LAB');program=d/'builds'/APP
    origin=e/'核验/prefix_source27_agreement.json';doc=read(origin)
    prev=e/'核验/rng_edges26_review.json';meta=read(program/'engine-only.json')
    must(doc['reference']==sha(f)and doc['evidence']==ref and len(doc['rows'])==16 and
        doc['summary']['late']['pairs']['AA']['before']==15 and doc['summary']['tree']['pairs']['AA']['matched']==1,'previous evidence')
    must(meta['program']==read(prev)['program']==sha(program/'bin/SkulGym.dll')and read(prev)['all_checked'] and
        meta['extension']['source']==sha(here/'support/RandomEdges.cs.in')and meta['game']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'lens')
    return dict(observation=sha(origin),previous=sha(prev),program=meta['program'],reference=ref['reference'],
        count=ref['size'],cut=ref['cut'],plan=sha(next((e.parent/'小骨实战/原版加速与自主玩家26').glob('43-*.md'))),
        code={n:sha(here/n)for n in ('prefix_phases.py','random_phase.py','first_split.py','contact_review.py','loop_budget.py',
         'same_input_panel.py','engine_only_review.py','repeat_prefix.py','suite.py','engine_run.py','resources.py','capacity.py')})
def jobs(name,c):
    flags=knobs(APP,dict(LAB_PRESENT_PATH='original',LAB_LOOP='1',LAB_SAMPLE_KIND='edges'))
    flags['LAB_EVENTS']='1'
    return [[slug(f'{name}_{i:02d}'),'--case',case,'--mode','engine','--build',APP,'--threads','1',
            '--frames',str(c['count']),'--batch','960','--extra',json.dumps(flags,separators=(',',':')),
            '--tape','@runs/prefix_source27_inputs/'+case+'.bin']for i,case in enumerate(ORDER)]
def plan(name,until):
    c=locked();e=envroot('SKUL_EVIDENCE')
    must(time.time()<until<=time.time()+86400,'enrollment')
    save(e/'work'/(slug(name)+'.json'),dict(issued=stamp(),until=until,versions={APP:c['program']},design=sha(e/'基准/design02.json'),
        driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),evidence=c,jobs=jobs(name,c)))
    print('REGISTERED',len(ORDER),c['count'])
def protocol(name):
    c=locked();e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(name)+'.json');v=read(f)
    must(v['jobs']==jobs(name,c)and v['evidence']==c and v['versions']=={APP:c['program']}and
         v['design']==sha(e/'基准/design02.json'),'version')
    return e,f,v,c
def first_change(a,b):
    """Ignore per-process object addresses. Keep changes in per-type identity order separate."""
    features=('timing','order','within_type_receiver','value','event_state')
    first={x:None for x in features};counts={x:0 for x in features}
    for t in sorted(set(a)|set(b)):
        left=a.get(t,[]);right=b.get(t,[])
        for k in features:
            def projection_(z):
                if k=='timing':return len(z)
                if k=='order':return [row[:2]for row in z]
                if k=='within_type_receiver':return [(row[:2],row[2])for row in z]
                if k=='value':return [row[3:6]for row in z]
                return [row[6]for row in z]
            # A timing difference does not itself imply a value or order mismatch.
            comparable=len(left)==len(right)or k=='timing'
            if k in ('value','within_type_receiver','event_state'):
                comparable&=all(q[:2]==r[:2]for q,r in zip(left,right))
            if comparable and projection_(left)!=projection_(right):
                counts[k]+=1
                if first[k]is None:first[k]=t
    return dict(first=first,counts=counts)
def normalize(path):
    result=defaultdict(list);seen=defaultdict(dict)
    with path.open(encoding='utf-8-sig')as f:
        for i,r in enumerate(csv.DictReader(f,delimiter='\t')):
            phase=r['phase'];must(int(r['sequence'])==i and phase in ('draw_begin','draw_end','contact','after'),'sequence')
            actor=r['key'];receiver=r['receiver']
            cohort=seen[actor];tag=cohort.setdefault(receiver,len(cohort))if receiver!='0'else -1
            result[int(r['tick'])].append((phase,actor,tag,float(r['value']),int(r['critical']),int(r['rawResult']),
                    tuple(int(r['r'+str(j)])for j in range(4))))
    return result
def inspect(tag):
    e,f,s,c=protocol(tag);book=e/'work'/(tag+'-receipts')
    must(read(book/'protocol.json')['protocol']==sha(f),'receipts')
    records=[];by=defaultdict(list);pairings=[]
    for job,case in zip(s['jobs'],ORDER,strict=True):
        k=job[0];ticket=book/(k+'.json');ack=read(ticket);p=e/'实验'/k
        tape=e/'实验/prefix_source27_inputs'/(case+'.bin')
        cfg=read(p/'manifest.json')
        must(ack['exit']==0 and len(ack['hashes'])==4 and all(sha(p/n)==h for n,h in ack['hashes'].items())
            and cfg['case']==read(e/'基准/design02.json')['cases'][case]and cfg['options']['extra']==json.loads(job[job.index('--extra')+1])
            and cfg['options']['tape']['sha']==sha(tape)==c['reference'][case]['prefix'],'configuration')
        metrics,views=inspect_one(p,tape,c['program'],1,c['count']);v,=views
        must(not metrics['alarms']and not metrics['page_growth']and metrics['finished']and metrics['callbacks']==v.num,'safety')
        detail,signal=clock(v.slot,v);logs=normalize(v.slot/'events-000.tsv')
        records.append(dict(label=k,case=case,receipt=sha(ticket),metrics=metrics,evidence=detail,
            unchanged_render=draws(v.slot,'original'),event_frames=len(logs)))
        by[case].append((k,signal,logs))
    for case,z in by.items():
        for (i,a,l),(j,b,r)in combinations(z,2):
            pairings.append(dict(case=case,left=i,right=j,projection=projection(a['trace'],b['trace']),
                phase=mismatch(a,b),events=first_change(l,r)))
    result=dict(study=sha(f),conditions=c,rows=records,pairs=pairings,checked=all(not x['evidence']['gaps']for x in records),
        scope='Relative event timing and first stage only. Internal changes inside one interval can cancel. No selector or modification of the random process.')
    dst=e/'核验'/(tag+'_stages.json')
    if dst.exists():must(read(dst)==json.loads(json.dumps(result)),'reproduce')
    else:save(dst,result)
    print('COVERAGE',result['checked'],len(records),sum(x['evidence']['observed']['samples']for x in records))
    for case in by:
        z=[r for r in pairings if r['case']==case]
        print(case,len(z),Counter(tuple(v['phase']['phase_labels'])for v in z),
            Counter(v['phase']['first_recorded_change']for v in z),
            sum(v['phase']['earlier_combat']for v in z),sum(v['phase']['at_same_update']for v in z))
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]))
    else:inspect(sys.argv[1])
