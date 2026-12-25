"""Same controller in fresh autonomous windows, without using game outcomes as a speed proxy.
A lower-level exposure, like facing a target, is not a sufficient task reward.
"""
from __future__ import annotations
from engine_run import *
from decision_pass import prepare,expose,strict_int
from cadence_panel import options,seeds_from,BUILD
from itertools import permutations
from evidence import result
from service_review import service
from block_review import interval
from key_review import analyze
from collections import Counter,defaultdict
import statistics,numpy as np
import gzip,random

ARMS=('stock','load','map')
CAP=24000

def inputs(case,arm,label,panel):
    must(arm in ARMS,'unregistered clock')
    cmd=[slug(label),'--panel',slug(panel),'--case',slug(case),'--mode','auto','--frames',str(CAP),'--batch','960']
    if arm=='stock':return cmd+['--build','stock','--threads','0']
    return cmd+['--build',BUILD,'--threads','1','--extra',json.dumps(options(arm),separators=(',',':'))]
def plan(panel,key,until,excluded):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');base=e/'基准';source=base/'design02.json';ctrl=read(base/'controller.json')
    must(time.time()<until<=time.time()+86400 and ctrl['identity']==read(source)['program'],'protocol or clock')
    seen=set(excluded)|set(seeds_from(read(source)))
    for p in base.glob('*.panel.json'):seen.update(seeds_from(read(p)))
    must(not(e/'work'/(slug(key)+'.json')).exists()and not(base/(slug(panel)+'.panel.json')).exists(),'new name')
    sys.path.insert(0,str(d/'stage9b'))
    from pilot.config import RunConfig
    from pilot.options import choose_tech
    order=list(permutations(ARMS));rng=random.Random('Native timing and decision exposure experiment 1');rng.shuffle(order)
    pairs=[];cases={};jobs=[];roles={};initial=len(seen)
    for i,(level,traits)in enumerate([(-1,'full'),(0,'none'),(3,'full'),(6,'none'),(10,'full'),(-1,'none')]):
        name=slug(panel+'_'+str(i));seed=rng.randrange(1,2**30)
        must(seed not in seen,'duplicate seed');seen.add(seed)
        settings=RunConfig(difficulty='normal'if level<0 else 'dm'+str(level),traits=traits,chapter=1,start='castle',
             skip_story=False,fps=0,cleared_through=level-1 if level>=0 else None)
        req=settings.payload(seed);req['techMask']=choose_tech('all',level,'auto',req['clearedThrough']if level>=0 else None)
        cases[name]=dict(request=req,type='castle',practice=False,wallet=dict(darkQuartz=0,unlocked=[],previous=None))
        pairs.append(dict(case=name,difficulty=level,traits=traits,sequence=order[i]+tuple(reversed(order[i]))))
    rng.shuffle(pairs)
    for j,g in enumerate(pairs):
        for r,arm in enumerate(g['sequence']):
            label=slug(f'{key}_{j}_{r}')
            jobs.append(inputs(g['case'],arm,label,panel));roles[label]=arm
    contract='All autonomous, one low-priority process at a time, two observations of each arm in six fresh starts. Count total inputs and ready combat decisions per observed wall second, observed death and censoring, first ready combat, 1000 and 3000 such observations and rooms 3, 5 and 10. Use batch time bounds. No victory scoring. No reroll for a missed event. Include all samples then separately exclude full pressure-affected blocks.'
    register=base/(panel+'.panel.json')
    save(register,dict(issued=stamp(),basis=sha(source),controller=ctrl['identity'],kind='engineering-prefix',cases=cases,
           groups=pairs,excluded=initial,frames=CAP,rule=contract,script=sha(Path(__file__))))
    tools={n:sha(here/n)for n in ['decision_pass.py','live_budget.py','cadence_panel.py','key_review.py','service_review.py']}
    save(e/'work'/(key+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
          capacity=sha(here/'capacity.py'),audit=tools,design=sha(source),panel=panel,extra_design=sha(register),
          jobs=jobs,roles=roles,old=ctrl['files']['bin/SkulGym.dll'],optimized=sha(d/'builds'/BUILD/'bin/SkulGym.dll'),purpose=contract))
    print('FROZEN',len(pairs),len(jobs),initial)
def bracket(points,batches):
    """points contains zero-based controls. Batch timestamps bound first confirmation."""
    i=int(points[0])if len(points)else None
    if i is None:return None
    then=0.;pos=0
    for rec in batches:
        last,steps,stamp0=rec[:3]
        must(pos+steps==last and stamp0>=then,'batch order')
        if i<last:return dict(index=i,lower=then,upper=stamp0)
        then=stamp0;pos=last
    raise ValueError('uncovered decision')
def marks(bits,room,batches):
    state=expose(bits);accum=np.cumsum(state['fighting'])
    arrive={'fight_'+str(k):bracket(np.flatnonzero(accum>=k),batches)for k in (1,1000,3000)}
    arrive.update({'room_'+str(k):bracket(np.flatnonzero(room>=k),batches)for k in (3,5,10)})
    return arrive
def inspect(p,arm,dll,case):
    d=p/'slot01';journal=d if arm=='stock'else d/'sample-000'
    cfg=read(p/'manifest.json')
    must(cfg['case']==case and cfg['options']['mode']=='auto'and cfg['options']['frames']==CAP and
         cfg['options']['extra']==({}if arm=='stock'else options(arm))and read(d/'admission.json')['dll']==dll,'treatment')
    core=result(p);z=prepare(d,0,check_meter=arm!='stock')
    metrics=read(d/'e000/result.json');b=read(d/'e000/batches.json');last=read(d/'e000/latest.json')
    must(b[-1][0]==z['frames']==metrics['frames']and(z['frames']==CAP or z['terminal']!='budget'),'bounded progress')
    rejected=bool(sum(z['issues'].values())or not z['terminal_connected'])
    detail={}
    if arm!='stock':
        from time_review import Trace
        side=analyze(Trace(d),None)
        service_run,records=service(p)
        must(service_run['controlled_inputs']==service_run['callback_count']==z['frames'],'receipt')
        detail=dict(unresolved=side['unresolved'],adjacent=side['raw_discrepancies'],native_history=side['cleared_ticks'],pacing=side['wait_s'],
                    queries=service_run['sentinels'],scaled=service_run['logic_speed'])
        rejected|=bool(side['unresolved']or any(z['alignment'].values())or detail['queries']['query_faults'])
    layout=read(journal/'planmeta.json')['columns'].split()
    with gzip.open(journal/'ledger.bin.gz','rb')as s:mat=np.frombuffer(s.read(),dtype='<f4').reshape(-1,len(layout))
    visits=marks(strict_int(mat[:,layout.index('live')]),strict_int(mat[:,layout.index('room')]),b)
    return dict(identity=p.name,arm=arm,n=z['frames'],terminal=z['terminal'],last_room=last['room'],chapter=last['chapter'],
        speed=metrics['rate'],control_s=z['wall'],lifecycle_s=core['wall'],inclusive=core['cold_rate'],code=detail,
        eligibility=z['live'],rate=z['rate'],milestones=visits,cpu_per_10k=metrics['process_cpu']*10000/z['frames'],
        ready_combat_inclusive=z['live']['fighting']['n']/core['wall'],pressure=core['resource']['pressure'],
        input_error=rejected,actions=z['control_path'],ledger=z['ledger'],consistency=z['issues'],limit=core['resource']['minimum'])
def paired_scores(group):
    if not group:return {}
    out={}
    for a,b in [('load','stock'),('map','stock'),('map','load')]:
        measures={}
        for metric in ['speed','inclusive','cpu_per_10k','fighting','ready_combat_inclusive']:
            ratios=[];zeros=[]
            for case,items in group.items():
                def average(arm):
                    rows=[x for x in items if x['arm']==arm]
                    must(len(rows)==2,'incomplete block')
                    values=[v['rate'][metric] if metric=='fighting'else v[metric]for v in rows]
                    return statistics.geometric_mean(values)if min(values)>0 else 0
                s=average(a);r=average(b)
                if not s or not r:zeros.append(case)
                else:ratios.append(s/r)
            measures[metric]=dict(result=interval(ratios)if ratios and not zeros else None,zero_blocks=zeros)
        out[a+'_'+b]=measures
    return out

def review(key,out):
    e=envroot('SKUL_EVIDENCE');src=e/'work'/(slug(key)+'.json');spec=read(src)
    must(all(sha(here/n)==v for n,v in spec['audit'].items()),'analysis drift')
    register=e/'基准'/(spec['panel']+'.panel.json')
    must(sha(register)==spec['extra_design'],'changed starts')
    g=read(register);results={};valid={}
    for group in g['groups']:
        case=group['case'];rows=[]
        jobs=[v for v in spec['jobs']if v[v.index('--case')+1]==case]
        for cmd,arm in zip(jobs,group['sequence'],strict=True):
            label=cmd[0];must(arm==spec['roles'][label]and cmd==inputs(case,arm,label,spec['panel']),'assignment')
            r=inspect(e/'实验'/slug(label),arm,spec['old'if arm=='stock'else'optimized'],g['cases'][case]);rows.append(r)
        results[case]=rows
        if all(not r['pressure']and not r['input_error']for r in rows):valid[case]=rows
        print(case,[(r['arm'],round(r['speed']),round(r['rate']['fighting']),r['last_room'],r['terminal']) for r in rows])
    pooled={}
    for arm in ARMS:
        rows=[r for q in results.values()for r in q if r['arm']==arm]
        workload=sum(r['control_s']for r in rows)
        pooled[arm]=dict(n=sum(r['n']for r in rows),episodes=len(rows),ends=Counter(v['terminal']for v in rows),
            speed=sum(v['n']for v in rows)/workload,combat_hz=sum(v['eligibility']['fighting']['n']for v in rows)/workload,
            reach={k:sum(bool(v['milestones'][k])for v in rows)for k in rows[0]['milestones']},active=workload)
    save(e/'核验'/(slug(out)+'.json'),dict(proof=sha(src),entries=results,all_blocks=paired_scores(results),complete_and_unpressured=paired_scores(valid),
         kept=list(valid),pooled=pooled,scope='Six starting conditions. Exposure to active combat is not reward or task success. Different clock semantics may change actions, scenes and terminal states.'))
    print('CLOSED',pooled,'unpressured',len(valid))
if __name__=='__main__':review(*sys.argv[1:3])
