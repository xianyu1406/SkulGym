"""Do identical Unity wait durations correspond to identical pre-action updates?
Diagnostic only. No new clock treatment or controller policy.
"""
from precontrol_gates import *
from pacing_review import sources
from build_probe import after

def inject(folder):
    transforms(folder)
    src=folder/'src';d=envroot('SKUL_LAB')
    must({p.name:sha(p) for p in src.glob('*.cs')}==read(d/'builds/mapgate26/manifest.json')['sources'],'same implementation')
    def actor(s):
        return after(s,'BeforeControl.Arm();LoadPacing.Arm();','WaitVisits.Start();')
    def clock(s):
        s=after(s,'LoadPacing.Handoff();','WaitVisits.Finish();')
        s=after(s,'var original=new WaitForSecondsRealtime(duration);','WaitVisits.NewWait(original,duration);')
        s=replace(s,'{kept++;return Real();}','{kept++;return WaitVisits.Sample(item,Real(),true);}')
        s=replace(s,'            return Time.realtimeSinceStartup;','            return WaitVisits.Sample(item,Time.realtimeSinceStartup,false);')
        s=replace(s,'"keepWaiting"),null,null,new HarmonyMethod(typeof(SimulationClock),"WaitSource")',
                  '"keepWaiting"),null,new HarmonyMethod(typeof(WaitVisits),"After"),new HarmonyMethod(typeof(SimulationClock),"WaitSource")')
        return s
    rewrite(src/'SimulationClock.cs',clock);rewrite(src/'AgentLink.cs',actor)
    shutil.copyfile(here/'support/WaitVisits.cs.in',src/'WaitVisits.cs')

def source():
    e=envroot('SKUL_EVIDENCE');a=e/'核验/pacer_test26_result.json'
    v=read(a);q=v['studies'][0]
    must(not v['extend']and q['close_fixed']and q['close_updates']and not q['elapsed_test'],'mechanism question')
    prior={arm:{t['origin']['initial_rng']for t in v['records'] if t['core']['arm']==arm}for arm in ('reference','hybrid','virtual')}
    must(len(prior['hybrid'])==len(prior['reference'])==1 and prior['hybrid']==prior['virtual']!=prior['reference'],'observed mismatch')
    return dict(prior=sha(a),observations=sources(),program=sha(Path(__file__)),observer=sha(here/'support/WaitVisits.cs.in'))

def assemble_observer(tag):
    d=envroot('SKUL_LAB')
    folder=build(tag,inject,('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','SceneDelivery.cs','Setup.cs',
          'GeometryTrial.cs','BeforeControl.cs','SimulationClock.cs','LoadPacing.cs','WaitVisits.cs'),source())
    old=read(d/'builds/mapgate26/manifest.json')['sources'];current=read(folder/'manifest.json')['sources']
    must(sorted(k for k in current if old.get(k)!=current[k])==['AgentLink.cs','SimulationClock.cs','WaitVisits.cs'],'delta')
    print('CREATED',tag,sha(folder/'bin/SkulGym.dll'))

def plan_probe(name,tag,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    study=e/'work/pacer_test26.json';prior=read(study);meta=read(d/'builds'/slug(tag)/'engine-only.json')
    must(meta['extension']==source()and meta['program']==sha(d/'builds'/tag/'bin/SkulGym.dll')and
       prior['code']==gate_basis() and prior['pilot']and time.time()<until<=time.time()+86400,'source')
    jobs=[];assign={};ids={};names=[]
    for i,old in enumerate(prior['jobs']):
        k=slug(name+'_%02d'%i);r=old.copy();oldk=r[0];names.append(oldk)
        r[0]=k;r[r.index('--build')+1]=tag;m=r.index('--extra')+1;a=json.loads(r[m])
        a['LAB_WAIT_EVIDENCE']='record';r[m]=json.dumps(a,separators=(',',':'))
        jobs.append(r);assign[k]=prior['assignments'][oldk];ids[k]=prior['inputs'][oldk]
    save(e/'work'/(slug(name)+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),
        design=sha(e/'基准/design02.json'),guard=sha(here/'resources.py'),methods=source(),code=gate_basis(),scripts=checked_sources(),
        jobs=jobs,versions={tag:meta['program']},cases=prior['cases'],assignments=assign,inputs=ids,prior=sha(study),prior_ids=names,
        observation='Filter waits by the actual constructor available to the existing clock observer. Record exact Single reads and returned decisions; leave the original comparison and loading mechanism intact. Is a repeated difference of one pre-control state change explained by the last observed wait ending one update earlier? May be falsified; no intervention or further deployment implied.'))
    print('REGISTERED',name,len(jobs))
if __name__=='__main__':
    if sys.argv[1]=='build':assemble_observer(sys.argv[2])
    else:plan_probe(sys.argv[2],sys.argv[3],float(sys.argv[4]))
