"""Test the causal role of a title-only phase intervention in unmodified combat.
Works only on the held engineering inputs in single-process no-policy replay.
"""
from variable_probe import *
from same_input_panel import checked_sources

TARGETS={'early':.25,'center':.50,'late':.75}
PILOT=('off','center','early','hold','late','late','hold','early','center','off')

def title(folder):
    delta(folder)
    src=folder/'src'
    expected=read(envroot('SKUL_LAB')/'builds/residual26/manifest.json')['sources']
    must({k.name:sha(k)for k in src.glob('*.cs')}==expected,'original passive variant')
    orig=(here/'support/TitleAlignment.cs.in').read_text('utf8')
    def actor(s):
        s=after(s,'            caps=Setup.Limits();','TitleAlignment.Begin();')
        s=replace(s,'ready=boot, isolated=isolated','ready=boot&&TitleAlignment.Ready, isolated=isolated')
        s=after(s,'            LaunchTrace.Sample();','TitleAlignment.Observe();')
        return before(s,'            Bench.Begin(episodeFrame,room);','            TitleAlignment.StartWorld(episodeFrame);\n')
    rewrite(src/'AgentLink.cs',actor)
    s=replace(orig,'if(NativeSlot.Enabled||!Application.isBatchMode||file!=null||','''if(NativeSlot.Enabled||!Application.isBatchMode||file!=null||
              Environment.GetEnvironmentVariable("LAB_MODE")!="engine"||
              Environment.GetEnvironmentVariable("LAB_PRESENT_PATH")!="original"||
              Environment.GetEnvironmentVariable("LAB_CALLBACKS")!="1"||
              Environment.GetEnvironmentVariable("PILOT_DECISION_LOG")!="no"||
              String.IsNullOrEmpty(Environment.GetEnvironmentVariable("LAB_TAPE"))||
              SystemInfo.graphicsDeviceType!=UnityEngine.Rendering.GraphicsDeviceType.Null||''')
    s=replace(s,'(mode!="observe"&&mode!="hold"&&mode!="center")',
                 '(mode!="early"&&mode!="late"&&mode!="hold"&&mode!="center")')
    s=replace(s,'if(mode!="observe")Time.captureFramerate=60;', 'Time.captureFramerate=60;')
    must(s.count('&&mode=="center"')==2,'phase control')
    s=s.replace('&&mode=="center"','&&mode!="hold"')
    s=replace(s,'double offset=(h*.5-r+h)%h;','''double goal=mode=="early"?.25:(mode=="late"?.75:.5);
                double offset=(h*goal-r+h)%h;''')
    s=s.replace('?.25',' ? 0.25').replace('?.75',' ? 0.75')
    must('Time.fixedDeltaTime='not in s and 'Time.timeScale='not in s and 'Simulate('not in s,'phase boundary')
    (src/'TitleAlignment.cs').write_text(s,encoding='utf8',newline='\n')

def binding():
    return {k:sha(here/k)for k in ('title_residual.py','support/TitleAlignment.cs.in','variable_probe.py',
             'variable_clock.py','build_cadence.py','build_probe.py','build_geometry.py','build_engine_only.py')}

def create(tag):
    e=envroot('SKUL_EVIDENCE')
    v=read(e/'核验/varying_pairs26.json')['summary']
    must(v['discovery']['physics_predicted']>=1 and v['additional']['physics_predicted']>=1,'prior explanation')
    b=build(tag,title,('ClockEpoch.cs','AgentLink.cs','BenchCore.cs','GeometryTrial.cs','TitleAlignment.cs'),
            dict(sources=binding(),prior=sha(e/'核验/varying_pairs26.json')))
    print('BUILT',tag,sha(b/'bin/SkulGym.dll'))

def design(name,tag,until,previous=None):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    panel,_,cases=population(e);variant=d/'builds'/slug(tag)
    src=read(variant/'engine-only.json');traces=read(e/'核验/residual_extension26.json')
    must(src['extension']['sources']==binding()and src['program']==sha(variant/'bin/SkulGym.dll')and
          src['extension']['prior']==sha(e/'核验/varying_pairs26.json')and time.time()<until<=time.time()+86400,'conditions')
    if previous:
        prev=e/'核验'/(slug(previous)+'.json');old=read(prev)
        must(old['pilot']and old['controlled']and old['ready_for_extension']and old['program']==src['program'],'pilot')
        indices=traces['cases']
        must(20 not in indices and len(set(indices))==len(indices)==8,'external support')
    else:
        indices=[20]
    jobs=[];roles={};blocks=[]
    for j in indices:
        c=cases[j]
        arms=['off','center']
        if c['assignment']:arms.reverse()
        order=arms+arms[::-1] if previous else list(PILOT)
        blocks.append(dict(c,order=order))
        for i,phase in enumerate(order):
            k=slug(f'{name}_{j:02d}_{i:02d}');roles[k]=phase
            env=knobs(tag,dict(LAB_LOOP='1',LAB_PRESENT_PATH='original'))
            env['LAB_TITLE_PHASE']=phase
            jobs.append([k,'--case',c['case'],'--mode','engine','--build',tag,'--frames',str(c['frames']),
               '--batch','960','--threads','1','--extra',json.dumps(env,separators=(',',':')),'--panel','heldperf',
               '--tape','@runs/'+c['reference']+'/slot01/actions.bin'])
    q=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
             capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),versions={tag:src['program']},
             panel='heldperf',extra_design=sha(panel),roles=roles,jobs=jobs,blocks=blocks,code=binding(),sources=checked_sources(),
             panel_source=sha(e/'核验/residual_extension26.json'),prior=sha(prev)if previous else None,targets=TARGETS,
             pilot=not previous,protocol='Original geometry. Continuous actual clocks in the game. Only one normal private title interval is targeted, all updates retained. Test before looking at outcomes: center +/-0.0001 of one step at first action, no mismatches in observed action count, predictions vs callbacks. In case 20, if schedules agree up to interval 6046, anticipate 2/3/4 fixed steps for quarter/half/three-quarter. Keep other divergences. All eligible prior non-discovery cases for extension, including cases without slowdown.')
    save(e/'work'/(slug(name)+'.json'),q);print('REGISTERED',name,len(jobs),indices)
if __name__=='__main__':
    if sys.argv[1]=='build':create(sys.argv[2])
    else:design(sys.argv[2],sys.argv[3],float(sys.argv[4]),*sys.argv[5:])
