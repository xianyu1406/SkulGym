"""Use the exact actor study prefix on two independently frozen policy-free rigs."""
from engine_run import *
from actor_review import load_actor
from engine_era import variant
from engine_only_review import inspect_one,projection
from interval_trial import random_boundaries
import itertools
import numpy as np

def basis():
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    tape=e/'实验/paced_open27_sequence/buttons.bin';cases=read(e/'work/paced_open27.json')
    path=e/'核验/paced_open27_interval.json';observed=read(path)
    must(observed['source']==sha(e/'work/paced_open27.json')and observed['technical']and observed['extend']and
         cases['parameters']['stream']==sha(tape)and tape.stat().st_size==6624*4,'actor reference')
    group=read(e/'work/core_epoch26.json');builds={}
    for code in (1,3):
        base=variant('tree',code);key=base['build']
        h=d/'builds'/key
        must(base['threads']==1 and read(h/'manifest.json')['dll']==sha(h/'bin/SkulGym.dll')==group['binaries'][key],'version')
        builds[key]=dict(assembly=group['binaries'][key],settings=base['flags'])
    return dict(ref=sha(path),sha=sha(tape),binaries=builds,case=read(e/'基准/design02.json')['cases']['castle'],
        code={k:sha(here/k) for k in ('engine_progress.py','engine_run.py','engine_era.py','engine_bench.py','evidence.py',
              'engine_only_review.py','interval_trial.py','actor_review.py','fidelity.py','service_review.py','suite.py')})

def cells(name,prior):
    e=envroot('SKUL_EVIDENCE');q=basis()
    roles=['candidate01','pureclock26'];parent=None
    if prior:
        f=e/'核验'/(slug(prior)+'_progress.json');s=read(f)
        must(s['extend']and not s['previous']and s['basis']==q,'first schedule')
        parent=dict(source=prior,receipt=sha(f));roles.reverse()
    jobs=[]
    for i,key in enumerate(roles+roles[::-1]):
        settings=q['binaries'][key]['settings']
        jobs.append([slug(f'{name}_{i:02d}'),'--case','castle','--mode','engine','--threads','1','--build',key,
           '--frames','6624','--batch','360','--extra',json.dumps(settings,separators=(',',':')),
           '--tape','@runs/paced_open27_sequence/buttons.bin'])
    return dict(guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),driver=sha(here/'engine_run.py'),
       basis=q,previous=parent,design=sha(e/'基准/design02.json'),jobs=jobs,versions={k:v['assembly']for k,v in q['binaries'].items()})
def plan(tag,expires,prior=None):
    p=envroot('SKUL_EVIDENCE')/'work'/(slug(tag)+'.json')
    must(time.time()+1200<expires<=time.time()+86400 and not p.exists(),'finite registration')
    v=cells(tag,prior)
    save(p,dict(v,issued=stamp(),until=expires));print('REGISTERED',tag,[q[q.index('--build')+1]for q in v['jobs']])
def check_plan(tag):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(tag)+'.json');s=read(f)
    previous=s['previous'];q=cells(tag,previous['source'] if previous else None)
    must(s==dict(q,issued=s['issued'],until=s['until']),'jobs')
    return e,f,s

def first(rows):
    hit=np.flatnonzero(rows)
    return dict(first=int(hit[0])if len(hit)else None,count=len(hit))
def to_actor(v,a,rng):
    n=v.num
    must(n==len(a['tick']),'same length')
    res={}
    for native,external in [('mask','requested'),('held','held'),('sampled','sampled'),('pressed','pressed'),('released','released'),
        ('room','room'),('roomNext','roomAfter'),('delta','step_dt'),('globalDt','globalDt'),('fixedDt','fixedDt'),('speed','scale')]:
        res[native]=first(v(native)!=a[external])
    res['updates']=first(v('fixedNext')-v('fixed')!=a['fixedAfter']-a['fixed'])
    # Body is measured at end of control by the passive rig and before the next
    # control in the actor. Last body position has no such counterpart.
    for field,key in [('px','x'),('py','y'),('hp','hp'),('hpmax','maxHp'),('taken','taken'),('damage','damage'),('gold','gold'),('bone','bones')]:
        res[field]=first(v(field)[:-1]!=a[key][1:])
    raw=np.column_stack([v('random'+k) for k in 'ABCD'])
    res['unity_state_post']=first(np.any(raw!=rng[:,1,:],axis=1))
    return res
def crossing(t,stats):
    idx=np.flatnonzero(t('roomNext')!=t('room'))
    times=[dict(step=int(i),seconds=float((t('endstamp')[i]-t('stamp')[0])/t.frequency),
        physics=int(t('fixedNext')[i]-t('fixed')[0]),room=int(t('roomNext')[i]))for i in idx]
    return dict(crossings=times,first=times[0]['seconds']if times else None,
        steps=int(sum(t('fixedNext')-t('fixed'))),physics_per_second=float(sum(t('fixedNext')-t('fixed'))/stats['active']),
        paused=int(np.sum(t('globalDt')==0)),scaled=float(t('globalDt').sum()),scaled_per_second=float(t('globalDt').sum()/stats['active']))

def report(tag):
    e,p,s=check_plan(tag);book=e/'work'/(tag+'-receipts')
    must(read(book/'protocol.json')['protocol']==sha(p),'start')
    streams=read(e/'核验/paced_open27_interval.json');references={}
    for r in streams['rows']:
        if r['arm']!='reference':continue
        f=e/'实验'/r['label']/'slot01';state=load_actor(f)[0]
        must(all(sha(f/key)==v for key,v in r['data']['hashes'].items()),'reference')
        references[r['label']]=(state,random_boundaries((f/'phase-random.bin').read_bytes(),state))
    must(len(references)==2,'comparison')
    tape=e/'实验/paced_open27_sequence/buttons.bin'
    rows=[];observed={};ok=True
    for job in s['jobs']:
        name=job[0];h=e/'实验'/name;k=job[job.index('--build')+1];file=book/(name+'.json');ticket=read(file)
        must(ticket['exit']==0 and len(ticket['hashes'])==4 and all(sha(h/a)==v for a,v in ticket['hashes'].items()),'receipt')
        v=read(h/'manifest.json')
        must(v['case']==s['basis']['case']and v['options']['tape']['sha']==sha(tape)and
             v['options']['extra']==s['basis']['binaries'][k]['settings'],'exposure')
        stats,views=inspect_one(h,tape,s['versions'][k],1,6624);view,=views;observed[name]=view
        must(stats['finished']and not stats['alarms']and not stats['page_growth']and stats['lanes'][0]['zero_ai'],'engine scope')
        differences={key:to_actor(view,*raw)for key,raw in references.items()}
        measures=crossing(view,stats)
        success=bool(measures['crossings']and not stats['lanes'][0]['exceptions']and
                not any(y[x]['count'] for y in differences.values()for x in ('mask','held','sampled','pressed','released')))
        ok=ok and success
        rows.append(dict(name=name,app=k,receipt=sha(file),valid=success,actual=stats,progress=measures,reference=differences))
        print(name,k,success,measures['crossings'][:1],measures['steps'],round(stats['rate'],2))
    comparisons=[dict(a=i,b=j,result=projection(observed[i],observed[j]))for i,j in itertools.combinations(observed,2)]
    destination=e/'核验'/(tag+'_progress.json')
    output=dict(basis=s['basis'],previous=s['previous'],approved=ok,extend=bool(ok and not s['previous']),
        allocation=sha(p),rows=rows,comparisons=comparisons,
        scope='Frozen, one-worker, no policy or training. Earlier adapter vs a bundle. Closely spaced launches do not establish distributional equivalence. Compare to the paced actor on common observations only.')
    if destination.exists():must(read(destination)==json.loads(json.dumps(output)),'repeat')
    else:save(destination,output)
    print('COMPLETE',ok,output['extend'])
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]),*sys.argv[4:])
    else:report(sys.argv[1])
