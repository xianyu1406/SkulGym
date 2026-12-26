"""Observe travel from the real reset to a native scene change. Fixed inputs only."""
from variable_probe import *
from same_input_panel import checked_sources

def stage(folder):
    delta(folder)
    src=folder/'src';d=envroot('SKUL_LAB')
    must({p.name:sha(p) for p in src.glob('*.cs')}==read(d/'builds/residual26/manifest.json')['sources'],'observer')
    def agent(s):
        s=after(s,'Setup.Validate(command,caps);Profile.configuring=command;Bench.Prepare();','SceneDelivery.Open();')
        s=after(s,'pendingLoads++;','SceneDelivery.Mark(4);')
        s=after(s,'pendingLoads--;','SceneDelivery.Mark(5);')
        s=after(s,'static void Entered(){','SceneDelivery.Mark(6);')
        s=before(s,'if(loading || Level.player==null','SceneDelivery.Mark(9);')
        return after(s,'Profile.configuring=null;Rescues.Start();','SceneDelivery.Mark(7);')
    def setup(s):
        s=replace(s,'Seed(c.seed);\n            level.Load(Target(c));','Seed(c.seed);SceneDelivery.Mark(1);\n            level.Load(Target(c));')
        s=replace(s,'Seed(c.seed);\n            var defense','Seed(c.seed);SceneDelivery.Mark(2);\n            var defense')
        return replace(s,'Seed(pendingSeed);','{Seed(pendingSeed);SceneDelivery.Mark(3);}')
    def core(s):
        s=before(s,'TransitionPace.Step(tick);','SceneDelivery.Frame(tick);')
        return before(s,'GeometryTrial.End();','SceneDelivery.Close();')
    rewrite(src/'AgentLink.cs',agent)
    rewrite(src/'Setup.cs',setup)
    rewrite(src/'BenchCore.cs',core)
    shutil.copyfile(here/'support/SceneDelivery.cs.in',src/'SceneDelivery.cs')

def stamp_files():
    return {k:sha(here/k)for k in ('support/SceneDelivery.cs.in','scene_delivery.py','variable_probe.py','build_geometry.py',
        'build_engine_only.py','same_input_panel.py','transition_review.py','route_prefix.py')}

def create(tag):
    e=envroot('SKUL_EVIDENCE')
    p=e/'核验/castle_prefix26.json';q=read(p)
    must(q['method']==sha(here/'route_prefix.py')and len(q['rows'])==4 and
         all(z['comparison']['position']['first']==927 and not z['comparison']['mask']['count']for z in q['rows']),'real observation')
    h=build(tag,stage,('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','GeometryTrial.cs','Setup.cs','SceneDelivery.cs'),
         dict(sources=stamp_files(),observation=sha(p)))
    print('READY',tag,sha(h/'bin/SkulGym.dll'))

def design(key,tag,until,action='survey',parent=None,source='late_control25_1',limit=1600):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');root=d/'builds'/slug(tag)
    meta=read(root/'engine-only.json');clock=e/'核验/castle_prefix26.json'
    must(meta['extension']==dict(sources=stamp_files(),observation=sha(clock))and
         meta['program']==sha(root/'bin/SkulGym.dll')and time.time()<until<=time.time()+86400,'conditions')
    must(source in ('late_control25_1','late_control25_2','longidx_mirror01')and type(limit)is int and 1400<=limit<=7200,'bounded study')
    t=Trace(e/'实验'/source/'slot01');keys=t.recording/'actions.bin'
    seed_case='mirror'if source=='longidx_mirror01'else'castle'
    must(t.spec['case']==read(e/'基准/design02.json')['cases'][seed_case]and keys.stat().st_size>=limit*4 and
         sha(keys)==t.facts()['tape'],'actions')
    if action=='survey':
        must(parent is None and source=='late_control25_1' and limit==1600,'survey first')
        arms=['passive']*4;prior=None
    else:
        f=e/'核验'/(slug(parent)+'.json');info=read(f);prior=sha(f)
        must(info['program']==meta['program']and info['coverage'] and info['eligible_runs']>=2,'diagnostics first')
        must(action in ('high','normal')and action in info['eligible_treatments'],'no-op or unscreened setting')
        if source!='late_control25_1':
            must(info['intervention']==action and info['advance'],'pilot before extension')
        arms=['passive',action,action,'passive',action,'passive','passive',action]
    jobs=[];blocks=[];labels={}
    for i,mode in enumerate(arms):
        k=slug(f'{key}_{i:02d}');labels[k]=mode
        env=knobs(tag,dict(LAB_LOOP='1',LAB_PRESENT_PATH='original'));env['LAB_LOAD_TEST']=mode
        must(env['LAB_WAIT_FOR']=='map' and 'LAB_WARM'not in env,'prior clock')
        jobs.append([k,'--case',seed_case,'--build',tag,'--mode','engine','--threads','1',
           '--frames',str(limit),'--batch','960','--extra',json.dumps(env,separators=(',',':')),
           '--tape','@runs/'+source+'/slot01/'+('sample-000/'if keys.parent.name=='sample-000'else'')+'actions.bin'])
        if i%4==0:blocks.append(dict(case=seed_case,sha=sha(keys),source=source,frames=limit))
        must((e/'实验'/jobs[-1][-1].removeprefix('@runs/'))==keys,'source path')
    spec=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
         capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),versions={tag:meta['program']},code=stamp_files(),
         methods=checked_sources(),previous=prior,jobs=jobs,blocks=blocks,roles=labels,intervention=action,
         purpose='Observe native scene delivery in the same command prefix. The sole candidate is a process-local loader setting while frozen with a live pending load and no map. Never force completion or alter game clocks, input or randomness. Compare map-missing seconds and real update counts, with progress, full trajectory, CPU, tail and memory safeguards. No promotion to training.')
    save(e/'work'/(slug(key)+'.json'),spec);print('REGISTERED',key,action,len(jobs),limit)

if __name__=='__main__':
    if sys.argv[1]=='build':create(sys.argv[2])
    else:design(sys.argv[2],sys.argv[3],float(sys.argv[4]),*sys.argv[5:])
