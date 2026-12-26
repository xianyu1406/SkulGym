"""Isolate the remaining excess updates after the early managed-clock trial failed its gate."""
from entry_clock_trial import *
from entry_clock_review import dependencies
from engine_run import *
from same_input_panel import checked_sources

KEYS={'accelerated':('passive','trace'),'reference':('paced','trace'),'virtual':('simulation','trace'),
      'waiting':('passive','missing'),'hybrid':('simulation','missing')}
SCOPE=('accelerated','hybrid','virtual','reference','waiting')
def transforms(folder):
    adjust(folder)
    src=folder/'src';d=envroot('SKUL_LAB')
    prev=read(d/'builds/enterclock26b/manifest.json')['sources']
    must({f.name:sha(f)for f in src.glob('*.cs')}==prev,'base build')
    def agent(s):
        s=after(s,'SceneDelivery.Open();BeforeControl.Arm();','LoadPacing.Arm();')
        return after(s,'LaunchTrace.Sample();BeforeControl.Update();','LoadPacing.Sample();')
    def clock(s):
        return after(s,'BeforeControl.Handoff(realtime,unscaled);','LoadPacing.Handoff();')
    rewrite(src/'AgentLink.cs',agent)
    rewrite(src/'SimulationClock.cs',clock)
    shutil.copyfile(here/'support/LoadPacing.cs.in',src/'LoadPacing.cs')

def gate_basis():
    e=envroot('SKUL_EVIDENCE');prior=e/'核验/enter_test26b_result.json'
    q=read(prior);g=q['studies'][0]
    must(q['pilot']and not q['eligible_to_extend']and g['all_recorded']and g['reference']and g['engaged']
         and g['actual_reset_time_ratio']<.9 and g['gap_reduction']<.5 and
         g['levels']['simulation']['native']>g['levels']['paced']['native']*2,'new question')
    return dict(previous=sha(prior),source=sha(Path(__file__)),dependency=definition(),
          observer=sha(here/'support/LoadPacing.cs.in'),clock=dependencies())
def assemble(tag):
    root=build(tag,transforms,('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','SceneDelivery.cs','Setup.cs',
                'GeometryTrial.cs','BeforeControl.cs','SimulationClock.cs','LoadPacing.cs'),gate_basis())
    pre=read(envroot('SKUL_LAB')/'builds/enterclock26b/manifest.json')['sources']
    new=read(root/'manifest.json')['sources']
    must(sorted(k for k in new if pre.get(k)!=new[k])==['AgentLink.cs','LoadPacing.cs','SimulationClock.cs'],'build')
    print('CREATED',tag,sha(root/'bin/SkulGym.dll'))

def plan_gate(key,tag,until,parent=None):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    folder=d/'builds'/slug(tag);meta=read(folder/'engine-only.json')
    must(meta['extension']==gate_basis()and meta['program']==sha(folder/'bin/SkulGym.dll')and time.time()<until<=time.time()+86400,'setup')
    if not parent:cases=[('castle','late_control25_1',1600)];h=None
    else:
        earlier=e/'核验'/(slug(parent)+'.json');x=read(earlier);h=sha(earlier)
        must(x['pilot'] and x['extend'] and x['program']==meta['program'],'no follow-up without predeclared support')
        cases=[(k,donor(k)['name'],2400)for k in ('tree','hero','combat','mirror')]
    jobs=[];designs=[];roles={};inputs={}
    for i,(k,original,n)in enumerate(cases):
        t=Trace(e/'实验'/original/'slot01');a=t.recording/'actions.bin'
        must(t.spec['case']==read(e/'基准/design02.json')['cases'][k]and t.facts()['tape']==sha(a)and a.stat().st_size>=4*n,'historical input')
        seq=list(SCOPE[i:]+SCOPE[:i]) if not parent else ['accelerated','reference','hybrid']
        if parent and i%2:seq.reverse()
        seq+=seq[::-1]
        designs.append(dict(case=k,source=original,n=n,arms=seq))
        for j,arm in enumerate(seq):
            label=slug(f'{key}_{i:02d}_{j:02d}');env=knobs(tag,dict(LAB_PRESENT_PATH='original',LAB_LOOP='1'))
            env.update(LAB_LOAD_TEST='passive',LAB_RESET_CLOCK=KEYS[arm][0],LAB_WAIT_SETUP=KEYS[arm][1])
            jobs.append([label,'--case',k,'--mode','engine','--threads','1','--build',tag,'--frames',str(n),'--batch','960',
                         '--extra',json.dumps(env,separators=(',',':')),'--tape','@runs/'+a.relative_to(e/'实验').as_posix()])
            roles[label]=arm;inputs[label]=sha(a)
    save(e/'work'/(slug(key)+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),
         design=sha(e/'基准/design02.json'),guard=sha(here/'resources.py'),code=gate_basis(),scripts=checked_sources(),
         jobs=jobs,versions={tag:meta['program']},cases=designs,assignments=roles,inputs=inputs,prior=h,pilot=not parent,
         purpose='Two factors before the first control only: pace missing maps and virtualize existing managed readers. The extra paced reference does not virtualize these readers. No post-hoc retiming of masks, RNG writes, bypass of native waits or game logic changes. Primary new metric is actual native physics count compared to paced preparation, separate from wall time and end-to-end performance.'))
    print('PLANNED',key,len(jobs))
if __name__=='__main__':
    if sys.argv[1]=='build':assemble(sys.argv[2])
    else:plan_gate(sys.argv[2],sys.argv[3],float(sys.argv[4]),*sys.argv[5:])
