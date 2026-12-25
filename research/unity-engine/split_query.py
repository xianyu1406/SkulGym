"""Separate opt-in read-only query experiment. No candidate can be another's oracle.
LiveObjects uses the pool route, other call sites use the hierarchy route.
The ordinary release and its rejection of ambiguous combinations stay untouched.
"""
from engine_run import *
from build_wait_probe import make_poll
from build_cadence import rewrite
from build_probe import make,replace
from async_wait_plan import arm
import re
def native_path(s):
    # Preserve the existing typed implementation only if the index is OFF.
    s=replace(s,'if(!enabled||SceneIndex.fallback){if(SceneIndex.fallback)SceneIndex.nativeAfter++;target.Clear();target.UnionWith(QueryAudit.Of<T>("SceneIndex"));return;}',
    '''if(!enabled){target.Clear();target.UnionWith(QueryAudit.Of<T>("SceneIndex"));return;}
            if(SceneIndex.fallback){SceneIndex.nativeAfter++;target.Clear();target.UnionWith(U.FindObjectsOfType<T>());return;}''')
    s=replace(s,'if(check)oracle=QueryAudit.Of<T>("SceneIndex");','if(check)oracle=U.FindObjectsOfType<T>();')
    s=replace(s,'if(tick==0)callsSinceCheck=0;','if(all)callsSinceCheck=15;')
    must(s.count('QueryAudit.Of')==1 and s.count('U.FindObjectsOfType<T>()')==2 and s.count('U.FindObjectsOfType<T>(true)')==1,'oracle topology')
    return s
def verify_mode(s):
    guard='''if(SceneIndex.on&&((Environment.GetEnvironmentVariable("LAB_QUERY")??"off")!="off"))
                throw new InvalidOperationException("two query paths cannot serve as each other's oracle");'''
    # Deliberately fail closed if a different instrumentation pair is requested.
    return replace(s,guard,'''string typedMode=Environment.GetEnvironmentVariable("LAB_QUERY")??"off";
            if(!UnityEngine.Application.isBatchMode ||
                !((!SceneIndex.on&&typedMode=="guarded")||
                  (SceneIndex.shadow&&typedMode=="dual")||
                  (SceneIndex.guarded&&typedMode=="guarded")))
                throw new InvalidOperationException("split observer configuration");''')
def overlay(folder,v):
    make_poll(folder,v)
    rewrite(folder/'src/SceneIndex.cs',native_path)
    rewrite(folder/'src/BenchCore.cs',verify_mode)
def compile_split(label,prior,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');q=e/'核验'/(slug(inventory)+'.json');sites=read(q)
    ref=d/'builds'/slug(prior);a=read(ref/'calls.json');man=read(ref/'manifest.json')
    must(a['source']==sha(q)and a['library']==sha(ref/'bin/SkulGym.dll')==man['dll']and
         sites['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'base program')
    folder=make(label,lambda b:overlay(b,sites));result=read(folder/'manifest.json')
    f=folder/'src';diff=sorted(k for k,h in man['sources'].items()if result['sources'].get(k)!=h)
    must(diff==['BenchCore.cs','SceneIndex.cs']and sorted(result['sources'])==sorted(man['sources']),'change set')
    must('Original<T>(kind,dynamicType)'in(f/'QueryPolicy.cs').read_text('utf8'),'typed reference')
    save(folder/'split.json',dict(prior=sha(ref/'manifest.json'),reference=a['library'],program=result['dll'],sources=diff,
         observer=sha(Path(__file__)),calls=sha(ref/'calls.json'),sites=sha(q)))
    print('INDEPENDENT ORIGINAL CALLS',diff)
def params(mode,probe=False):
    cfg=arm('required')
    pairs={'native_checks':('audit','dual'),'typed':('off','guarded'),'split':('guarded','guarded')}
    k,v=pairs[mode];cfg.update(LAB_INDEX=k,LAB_QUERY=v)
    if probe:cfg['LAB_LOOP']='1'
    return cfg
def head(tag,build,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    must(time.time()<until<=time.time()+86400 and not(e/'work'/(slug(tag)+'.json')).exists(),'new protocol')
    folder=d/'builds'/slug(build);info=folder/'split.json';v=read(info)
    must(v['observer']==sha(Path(__file__))and v['program']==sha(folder/'bin/SkulGym.dll'),'new build')
    return dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
        design=sha(e/'基准/design02.json'),versions={build:v['program']},private_build=sha(info),jobs=[],roles={},
        audit={k:sha(here/k) for k in ('split_query.py','split_review.py','verify_queries.py','async_wait_plan.py','service_review.py')})
def command(name,case,build,n,condition,loop=False):
    return [slug(name),'--case',slug(case),'--mode','auto','--build',build,'--frames',str(n),'--batch','960','--threads','1',
       '--extra',json.dumps(params(condition,loop),separators=(',',':'))]
def shadow(tag,build,until):
    e=envroot('SKUL_EVIDENCE');v=head(tag,build,until)
    blocks=(('tree',7200),('combat',12000),('chimera',14400),('late',19200),('hero',14400),('mirror',72000),('castle',120000))
    for j,(case,n)in enumerate(blocks):
        label=slug(f'{tag}_{j}')
        v['jobs'].append(command(label,case,build,n,'native_checks'));v['roles'][label]='native_checks'
    v.update(purpose='All autonomous, native results returned for both routes. Check every noninitial, nontransition pool refresh and every hierarchical search. Reject use of unchecked results on any fault, missing proof, pressure alert, edge or progress fault. Keep missed opportunities and early deaths.')
    save(e/'work'/(tag+'.json'),v);print('SHADOW',len(blocks),sum(n for _,n in blocks))
def measure(tag,build,until,authorization):
    e=envroot('SKUL_EVIDENCE');v=head(tag,build,until)
    a=e/'核验'/(slug(authorization)+'.json');b=read(a)
    must(b['mode']=='native_checks' and b['program']==v['versions'][build] and b['eligible_for_speed_trial'] and
         b['source']==sha(here/'split_review.py')and len(b['rows'])==7,'native audit required')
    src=e/'work/fresh_main01.json';base=read(src);panel=base['panel']
    must(sha(e/'基准'/(panel+'.panel.json'))==base['extra_design']and v['design']==base['design'],'registered initial states')
    v.update(panel=panel,extra_design=base['extra_design'],authorization=sha(a),original_workload=sha(src),input_sha={},experiment_blocks=[],
       purpose='All 24 available matched engineering tapes, each arm twice in balanced reversed order. Primary contrast is geometric per-case rate over the common observed prefix, paired by case. Include all arms, report pressure and delivery failures separately. Also analyze full rate, CPU, refresh time, private memory, p95, p99, extra state distance, positions, held masks, termination, native or sampled query coverage. No training, no winning claims.')
    for j,case in enumerate(base['blocks']):
        order=['typed','split']if j%2==0 else['split','typed']
        tape=case['source']+'/slot01/actions.bin'
        must(sha(e/'实验'/tape)==case['sha'],'previous tape')
        v['experiment_blocks'].append(dict(case=case['case'],frames=case['frames'],sequence=order+order[::-1],reference=case['source']))
        for k,mode in enumerate(order+order[::-1]):
            label=slug(f'{tag}_{j}_{k}')
            cmd=command(label,case['case'],build,case['frames'],mode);cmd[cmd.index('--mode')+1]='full'
            cmd+=['--panel',panel,'--tape','@runs/'+tape]
            v['jobs'].append(cmd);v['roles'][label]=mode;v['input_sha'][label]=case['sha']
    must(len(v['jobs'])==96,'all cases')
    save(e/'work'/(tag+'.json'),v);print('FROZEN',len(v['jobs']),len(v['experiment_blocks']))
if __name__=='__main__':
    a=sys.argv
    if a[1]=='build':compile_split(*a[2:5])
    elif a[1]=='shadow':shadow(a[2],a[3],float(a[4]))
    elif a[1]=='measure':measure(a[2],a[3],float(a[4]),a[5])
    else:raise ValueError(a[1])
