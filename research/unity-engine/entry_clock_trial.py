"""Instrument the reset interval without altering the gameplay timer or input tape."""
from scene_delivery import stage,stamp_files
from variable_probe import *
from same_input_panel import checked_sources

ROLES=('passive','paced','simulation')

def definition():
    return {k:sha(here/k)for k in [*stamp_files(),'support/BeforeControl.cs.in','entry_clock_trial.py']}

def adjust(folder):
    stage(folder)
    root=folder/'src';d=envroot('SKUL_LAB')
    must({p.name:sha(p)for p in root.glob('*.cs')}==read(d/'builds/arrivals26/manifest.json')['sources'],'start from observer')
    def clock(s):
        s=replace(s,'            realtime=ClockEpoch.ManagedNow();','            realtime=BeforeControl.Real();')
        s=replace(s,'            unscaled=ClockEpoch.NowUnscaled();','            unscaled=BeforeControl.Unscaled();\n            BeforeControl.Handoff(realtime,unscaled);')
        s=replace(s,'if(!active||!test)return ClockEpoch.ManagedNow();','if(!active||!test)return BeforeControl.Real();')
        s=replace(s,'if(!active||!test)return ClockEpoch.NowUnscaled();','if(!active||!test)return BeforeControl.Unscaled();')
        s=replace(s,'if(!active||!test||Time.inFixedTimeStep)return Time.unscaledDeltaTime;',
                  'if(!active||!test||Time.inFixedTimeStep)return BeforeControl.UnscaledDt();')
        k='(active||ClockEpoch.Carrying)&&test'
        must(s.count(k)==2,'tagged wait read')
        return s.replace(k,'(active||ClockEpoch.Carrying||BeforeControl.Virtual)&&test')
    def agent(s):
        s=after(s,'Bench.Prepare();SceneDelivery.Open();','BeforeControl.Arm();')
        return after(s,'LaunchTrace.Sample();','BeforeControl.Update();')
    rewrite(root/'SimulationClock.cs',clock);rewrite(root/'AgentLink.cs',agent)
    shutil.copyfile(here/'support/BeforeControl.cs.in',root/'BeforeControl.cs')

def evidence():
    e=envroot('SKUL_EVIDENCE');prior=e/'核验/map_observe26_review.json'
    rows=read(prior)['rows']
    def unique(type_id):
        return {q['state']for r in rows for q in r['trace']['reset_events']if q['kind']==type_id and q['step']==0}
    must(len(rows)==4 and len(unique(1))==len(unique(2))==len(unique(4))==1 and len(unique(6))>1,'earlier divergence')
    return dict(prior=sha(prior),methods=definition())

def create(tag):
    root=build(tag,adjust,('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','SceneDelivery.cs','Setup.cs',
                       'GeometryTrial.cs','BeforeControl.cs','SimulationClock.cs'),evidence())
    prior=read(envroot('SKUL_LAB')/'builds/arrivals26/manifest.json')['sources']
    cur=read(root/'manifest.json')['sources']
    must(sorted(k for k in cur if cur[k]!=prior.get(k))==['AgentLink.cs','BeforeControl.cs','SimulationClock.cs'],'controlled differences')
    print('CREATED',tag,sha(root/'bin/SkulGym.dll'))

def design(name,tag,until,previous=None):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    r=d/'builds'/slug(tag);meta=read(r/'engine-only.json')
    must(time.time()<until<=time.time()+86400 and meta['program']==sha(r/'bin/SkulGym.dll')and meta['extension']==evidence(),'identity')
    modules=checked_sources()
    if previous is None:
        picks=[('castle','late_control25_1',1600)]
        prior=None
    else:
        f=e/'核验'/(slug(previous)+'.json');v=read(f);prior=sha(f)
        must(v['pilot']and v['eligible_to_extend'] and v['program']==meta['program'],'pilot or resource scope')
        picks=[(c,donor(c)['name'],min(2400,donor(c)['frames']))for c in ('hero','tree','combat','mirror')]
    jobs=[];table={};ids={};cases=[]
    for j,(c,run,n) in enumerate(picks):
        h=e/'实验'/run;t=Trace(h/'slot01');p=t.recording/'actions.bin'
        must(t.spec['case']==read(e/'基准/design02.json')['cases'][c]and sha(p)==t.facts()['tape']and p.stat().st_size>=4*n,'source')
        v=list(ROLES[j%3:]+ROLES[:j%3]);v+=v[::-1]
        cases.append(dict(case=c,run=run,steps=n,arms=v,digest=sha(p)))
        for idx,a in enumerate(v):
            k=slug(f'{name}_{j:02d}_{idx:02d}')
            env=knobs(tag,dict(LAB_PRESENT_PATH='original',LAB_LOOP='1'))
            env.update(LAB_LOAD_TEST='passive',LAB_RESET_CLOCK=a)
            jobs.append([k,'--case',c,'--mode','engine','--build',tag,'--threads','1','--frames',str(n),
              '--batch','960','--extra',json.dumps(env,separators=(',',':')),'--tape','@runs/'+p.relative_to(e/'实验').as_posix()])
            table[k]=a;ids[k]=sha(p)
    save(e/'work'/(slug(name)+'.json'),dict(driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),
          guard=sha(here/'resources.py'),design=sha(e/'基准/design02.json'),issued=stamp(),until=until,
          versions={tag:meta['program']},jobs=jobs,assignments=table,inputs=ids,cases=cases,prior=prior,pilot=not previous,
          code=definition(),host=modules,purpose='Reset only. Original interval, paced preparation at about 60 actual updates per second, or early activation of managed 60 Hz time. Keep every native callback, seed, action, wait and physics step. No throughput credit for fewer pre-control frames. Compare reset seconds, observed updates, state at seed/load/first control and the full fixed-input suffix per arm. Validation gates precommitted separately.'))
    print('REGISTERED',len(jobs),name)

if __name__=='__main__':
    if sys.argv[1]=='build':create(sys.argv[2])
    else:design(sys.argv[2],sys.argv[3],float(sys.argv[4]),*sys.argv[5:])
