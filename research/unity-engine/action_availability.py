"""Link the independent player's masks to actual dash readiness and response.
All eligible prototypes are selected on the engineering split only.
"""
from build_engine_only import *
from build_probe import after,before
from engine_bench import knobs
from engine_only_review import Trace,projection,inspect_one
from actor_review import load_actor
from itertools import combinations
import numpy as np

SOURCES=dict(tree=('actor_jobs26b_00','raw_worker26_05_tree'),hero=('actor_jobs26b_04','raw_worker26_00_hero'))
FIELDS=['tick','unity','actions','running','usable','evading','invulnerable','remain']
def instrumentation(folder):
    src=folder/'src';d=envroot('SKUL_LAB')
    must({f.name:sha(f)for f in src.glob('*.cs')}==read(d/'builds/pureclock26/manifest.json')['sources'],'independent reader')
    def bench(t):
        t=after(t,'HeapWatch.Start(root,stream);','ActionAvailability.Start(root,stream);')
        return after(t,'HeapWatch.Stop();','ActionAvailability.Close();')
    rewrite(src/'BenchCore.cs',bench)
    rewrite(src/'AgentLink.cs',lambda s:after(s,'Bench.Begin(episodeFrame,room);CallbackWatch.Begin(instance,episodeFrame);',
          'ActionAvailability.Read(episodeFrame,Level.player);'))
    shutil.copyfile(here/'support/ActionAvailability.cs.in',src/'ActionAvailability.cs')
def code():
    return {q:sha(here/q)for q in ('action_availability.py','support/ActionAvailability.cs.in','engine_only_review.py',
        'actor_review.py','build_engine_only.py','engine_run.py','resources.py','evidence.py','suite.py')}
def confirm():
    e=envroot('SKUL_EVIDENCE');p=e/'核验/actor_jobs26b_result.json';f=e/'核验/actor_jobs26b_pairs.json'
    q=read(p);z=read(f)
    must(z['raw']==sha(p)and q['accepted']and q['scope']=='workers'and q['software']['actor_review.py']==sha(here/'actor_review.py')
       and len(z['data'])==2 and all(u['comparable_projection']and u['identical_sparse_logs']for u in z['data']),'require real repeated actor matches')
    return dict(result=sha(p),agreement=sha(f),method=code())
def assemble(tag):
    root=build(tag,instrumentation,('AgentLink.cs','ClockEpoch.cs','BenchCore.cs','ActionAvailability.cs'),confirm())
    print('CREATED',tag,sha(root/'bin/SkulGym.dll'))
def bind(case):
    e=envroot('SKUL_EVIDENCE');actor,baseline=SOURCES[case];h=e/'实验'/actor/'slot01'
    base=Trace(e/'实验'/baseline/'slot01');a,_,_,_=load_actor(h)
    info=read(e/'核验/actor_jobs26b_result.json')['rows'][0 if case=='tree'else 4]
    must(all(sha(h/q)==v for q,v in info['measurement'].items()) and info['actual']==info['target']==base.num and
        base.spec['case']==read(e/'基准/design02.json')['cases'][case]==read(h.parent/'manifest.json')['case'],'actor identity')
    same=[('fixedDt','fixedDt'),('step_dt','delta'),('scale','speed'),('globalDt','globalDt'),('requested','mask'),
          ('held','held'),('pressed','pressed'),('released','released')]
    visible=[('maxHp','hpmax'),('kills','kills'),('gold','gold'),('bones','bone'),('room','roomNext'),
             ('hp','hp'),('x','px'),('y','py'),('taken','taken'),('damage','damage')]
    must(all(np.array_equal(a[k],base(n))for k,n in same)and
         all(np.array_equal(a[k][1:],base(n)[:-1])for k,n in visible)and
         np.array_equal(a['fixedAfter']-a['fixed'],base('fixedNext')-base('fixed')),'matched player exposure')
    return dict(name=actor,reference=baseline,inputs=sha(h/'actions.bin'),meter=sha(h/'actor.f64'),
         observed=sha(base.slot/'meter-000.f64'),frames=base.num)
def design(name,tag,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');root=d/'builds'/slug(tag)
    m=read(root/'engine-only.json')
    must(m['program']==sha(root/'bin/SkulGym.dll')and m['extension']==confirm()and time.time()<until<=time.time()+86400,'build')
    origins={k:bind(k)for k in SOURCES};jobs=[]
    for i,c in enumerate(('tree','hero','hero','tree')):
        mask=origins[c];env=knobs(tag,{});env['LAB_ACTION_AUDIT']='1'
        jobs.append([slug(f'{name}_{i:02d}'),'--case',c,'--mode','engine','--threads','1','--build',tag,
             '--frames',str(mask['frames']),'--batch','960','--extra',json.dumps(env,separators=(',',':')),
             '--tape','@runs/'+mask['name']+'/slot01/actions.bin'])
    save(e/'work'/(slug(name)+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),
       design=sha(e/'基准/design02.json'),guard=sha(here/'resources.py'),code=confirm(),versions={tag:m['program']},jobs=jobs,
       origins=origins,question='For each observed positive damage-counter event, did the active action actually report canUse? Measure action-ready/running/evading/protected at the preceding control and over three and nine controls. Only compare to a live actor after both independent replays agree on actual inputs, state projections and readback. Same source repeated once per worker order is one trajectory. No future input is exposed to a policy.'))
    print('REGISTERED',len(jobs))

def decode(t):
    path=t.slot/'dash-window.bin'
    records=np.fromfile(path,dtype=[(k,'<i4'if k!='remain'else'<f4')for k in FIELDS])
    must(len(records)==t.num and np.array_equal(records['tick'],np.arange(t.num))and
      np.array_equal(records['unity'],t('unity'))and np.all(np.isfinite(records['remain'])),'clock')
    must(np.all(np.isin(records['invulnerable'],(-1,0,1)))and np.all(np.isin(records['evading'],(-1,0,1)))and
         np.all((records['actions']>=0)&(records['usable']>=0)&(records['usable']<=records['actions'])&
            (records['running']>=0)&(records['running']<=records['actions'])),'native actions')
    return records

def availability(records,player):
    pressed=player['pressed'].astype('i4');dash=(pressed&32)!=0;swapped=(pressed&512)!=0
    events=np.flatnonzero(np.diff(player['taken'])>0)+1
    windows=[];exposed=(player['blocked']==0)&(player['dialogue']==0)&(player['interacting']==0)&(player['scale']>0)&(player['enemyCount']>0)
    for u in events:
        t=int(u);last=t-1
        prior=np.flatnonzero(dash[:t]);start=int(prior[-1])if len(prior)else None
        stages={}
        for lag in (1,3,9,21):
            lo=max(0,t-lag);s=slice(lo,t)
            stages[str(lag)]=dict(n=t-lo,can=int(np.count_nonzero(records['usable'][s]>0)),
                running=int(np.count_nonzero(records['running'][s])),dodge=int(np.count_nonzero(records['evading'][s]>0)),
                shield=int(np.count_nonzero(player['shield'][s]>0)),unscaled=int(np.count_nonzero(exposed[s])),
                invulnerable=int(np.count_nonzero(records['invulnerable'][s]>0)),
                dash=int(dash[s].sum()),swap=int(swapped[s].sum()))
        windows.append(dict(hit=t,taken=float(player['taken'][t]-player['taken'][last]),hp=float(player['hp'][t]-player['hp'][last]),
             previous_dash=start,age=t-start if start is not None else None,
             cooldown=float(records['remain'][last]),ranges=stages))
    return dict(inputs=len(records),events=windows,eligible=int(exposed.sum()),ready=int((exposed&(records['usable']>0)).sum()),
         dash_attempts=int(dash.sum()),attempts_when_ready=int((dash&(records['usable']>0)).sum()),
         positive_cooldown_but_ready=int(((records['remain']>0)&(records['usable']>0)).sum()),
         absent=int((records['actions']==0).sum()),not_ready_at_damage=sum(x['ranges']['1']['can']==0 for x in windows),
         any_9=sum(x['ranges']['9']['can']>0 for x in windows))
def review(name,out):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(name)+'.json');s=read(f);book=f.parent/(name+'-receipts')
    must(read(book/'protocol.json')['protocol']==sha(f)and s['code']==confirm() and s['origins']=={k:bind(k)for k in SOURCES},'bindings')
    data={};included=True
    for case,origin in s['origins'].items():
        ref=Trace(e/'实验'/origin['reference']/'slot01');actor=e/'实验'/origin['name']/'slot01'
        states=load_actor(actor)[0];witness=[];sets=[];rows=[]
        for job in s['jobs']:
            if job[job.index('--case')+1]!=case:continue
            k=job[0];h=e/'实验'/k;proof=book/(k+'.json');ticket=read(proof)
            must(ticket['exit']==0 and len(ticket['hashes'])==4 and all(sha(h/n)==v for n,v in ticket['hashes'].items()),'receipt')
            cfg=read(h/'manifest.json');options=cfg['options']
            must(cfg['case']==ref.spec['case']and options['extra']==json.loads(job[job.index('--extra')+1])
               and options['tape']['sha']==origin['inputs'],'program')
            m,ts=inspect_one(h,actor/'actions.bin',next(iter(s['versions'].values())),1,origin['frames'])
            t=ts[0];observed=decode(t)
            must(not m['alarms']and not m['page_growth']and m['callbacks']==t.num,'protection')
            sets.append(t);witness.append(observed)
            rows.append(dict(receipt=sha(proof),trace=sha(t.slot/'dash-window.bin'),run=m,reference=projection(ref,t)))
        must(len(sets)==2,'replication')
        contrast=projection(*sets)
        matches={k:bool(np.array_equal(witness[0][k],witness[1][k]))for k in FIELDS if k!='unity'}
        good=all(matches.values())and contrast['equivalent']and all(z['reference']['equivalent']for z in rows)
        if good:
            observed=witness[0]
            good=bool(np.array_equal(observed['actions']>0,states['hasDash']>0)and
              np.array_equal(observed['invulnerable']>0,states['invulnerable']>0)and
              np.array_equal(observed['remain'][observed['actions']>0],states['dashCd'][observed['actions']>0]))
        included=included and good
        summary=availability(witness[0],states)if good else None
        data[case]=dict(native=rows,comparison=contrast,same_readers=matches,eligible=good,windows=summary)
        print(case,good,{k:v for k,v in summary.items()if k!='events'}if summary else None)
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(f),evidence=data,all_matched=included,
          scope='Last observed native pre-action canUse in an independently reproduced trajectory. No health loss is interpreted as caused by cooldown or a model without an explicit intervention.'))
if __name__=='__main__':
    if sys.argv[1]=='build':assemble(sys.argv[2])
    elif sys.argv[1]=='plan':design(sys.argv[2],sys.argv[3],float(sys.argv[4]))
    else:review(*sys.argv[1:3])
