"""Fresh starts for an independent test after screening engineering options.
No measured start is reused as a winner test. Original settings and actor are read only.
"""
from engine_run import *
from cadence_panel import seeds_from
from journal_trial import options
from itertools import permutations
import random
N=38400
def reserve(panel,exclude):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    home=e/'基准';f=home/(slug(panel)+'.panel.json');source=home/'design02.json';q=read(source)
    must(not f.exists()and q['program']==read(home/'controller.json')['identity'],'fresh start')
    seen=set(exclude)|set(seeds_from(q))
    for v in home.glob('*.panel.json'):seen.update(seeds_from(read(v)))
    n=len(seen)
    sys.path.insert(0,str(d/'stage9b'))
    from pilot.config import RunConfig
    from pilot.options import choose_tech
    entries={};groups=[];rng=random.Random('Independent actor panel after query and transaction screening 1')
    orders=list(permutations(('stock','reference','candidate')));rng.shuffle(orders)
    for i,(level,traits)in enumerate([(-1,'none'),(-1,'full'),(0,'none'),(4,'full'),(7,'none'),(10,'full')]):
        name=slug(panel+'_'+str(i));seed=rng.randrange(1,2**30)
        must(seed not in seen,'new start collision');seen.add(seed)
        cfg=RunConfig(difficulty='normal'if level<0 else 'dm'+str(level),traits=traits,chapter=1,start='castle',
             skip_story=False,fps=0,cleared_through=level-1 if level>=0 else None)
        req=cfg.payload(seed);req['techMask']=choose_tech('all',level,'auto',req['clearedThrough']if level>=0 else None)
        entries[name]=dict(request=req,type='castle',practice=False,wallet=dict(darkQuartz=0,unlocked=[],previous=None))
        groups.append(dict(case=name,difficulty=level,traits=traits,order=list(orders[i]+orders[i][::-1])))
    rng.shuffle(groups)
    save(f,dict(basis=sha(source),controller=q['program'],kind='engineering-prefix',role='independent, finite last-stage verification',
       cases=entries,groups=groups,excluded=n,issued=stamp(),generator=sha(Path(__file__)),cap=N,
       scope='Active controls per second, usable combat observations per second and maximum planner time. Keep all repeated starts and early ends. Frozen old binary vs instrumented pre-change path and selected option. Each arm twice. No training or win claims.'))
    print('RESERVED',n,len(groups),sha(f))

def choose(split,transactions):
    must(split['mode']=='paired'and len(split['blocks'])==24 and transactions['phase']=='factorial'and
         len(transactions['observations'])==16,'all registered tests')
    query_fail=any(r['issues']for r in split['rows'])
    c=split['all_cases']
    stable=[k for k in ('observable_drift','physics','terminal_disagreement')if
             c['drift'][k]['ab_minus_within']['interval'][0]>0]
    active=c['ratios']['common_rate']
    adopt_index=not query_fail and not stable and active['interval'][0]>1
    entries=transactions['by_arm'];contrasts=transactions['contrast']
    speed=contrasts['rate']['ratios']
    eligible=not any(z['issues']for z in entries.values())
    candidate='original'
    if eligible:
        # A joint screen was specified. Do not search combinations for the fastest subset after a failure.
        lower_tail=entries['both']['max_core_median_ms']<entries['original']['max_core_median_ms']
        positive=speed['both_vs_old']['estimate']>1.
        if positive and lower_tail:candidate='both'
    return dict(index=adopt_index,transactions=candidate,query_issues=query_fail,extra_drift=stable,
       transaction_issues=not eligible,material=adopt_index or candidate!='original')
def combined_source(folder,data):
    from journal_trial import inject
    from split_query import native_path,verify_mode
    from build_cadence import rewrite
    inject(folder,data)
    rewrite(folder/'src/SceneIndex.cs',native_path)
    rewrite(folder/'src/BenchCore.cs',verify_mode)
def join(tag,first,second,inventory):
    from build_probe import make
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    a,b=[read(d/'builds'/slug(n)/'manifest.json')for n in (first,second)]
    q=e/'核验'/(slug(inventory)+'.json')
    must(read(q)['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'program')
    folder=make(tag,lambda f:combined_source(f,read(q)));v=read(folder/'manifest.json')
    changed=sorted(k for k,val in v['sources'].items()if val!=a['sources'].get(k))
    must(changed==['BenchCore.cs','SceneIndex.cs']and v['sources']['SceneIndex.cs']==b['sources']['SceneIndex.cs']and
         a['controller']==b['controller']==v['controller'],'overlay difference')
    save(folder/'joined.json',dict(cost=a['dll'],index=b['dll'],program=v['dll'],scanned=sha(q),join=sha(Path(__file__))))
def reference_options(mode,choice):
    must(mode in ('candidate','reference'),'treatment')
    z=options(choice['transactions']if mode=='candidate'else 'original')
    if mode=='candidate'and choice['index']:z['LAB_INDEX']='guarded'
    return z
def create_job(key,case,panel,build,role,choice):
    row=[slug(key),'--case',slug(case),'--panel',slug(panel),'--mode','auto','--frames',str(N),'--batch','960']
    if role=='stock':return row+['--build','stock','--threads','0']
    return row+['--build',slug(build),'--threads','1','--extra',json.dumps(reference_options(role,choice),separators=(',',':'))]
def register(key,panel,build,split_id,transactions_id,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    reg=e/'基准'/(slug(panel)+'.panel.json');v=read(reg)
    must(time.time()<until<=time.time()+86400 and v['cap']==N and v['generator']==sha(Path(__file__)),'locked panel')
    files=[e/'核验'/(slug(name)+'.json')for name in (split_id,transactions_id)]
    split,x=map(read,files);selection=choose(split,x)
    mode=slug(build);path=d/'builds'/mode
    desc=read(path/'manifest.json');ident=sha(path/'bin/SkulGym.dll')
    must(ident==desc['dll']and all(sha(path/'src'/k)==val for k,val in desc['sources'].items()),'source binding')
    reference=desc['dll']
    if selection['index']:
        combo=read(path/'joined.json')
        must(combo['program']==ident and combo['index']==split['program']and combo['cost']==x['binary'],'joined identity')
    else:must(x['binary']==ident,'cost identity')
    jobs=[];roles={}
    for i,g in enumerate(v['groups']):
        order=g['order']if selection['material']else [k for k in g['order']if k!='candidate']
        for j,role in enumerate(order):
            name=slug(f'{key}_{i}_{j}')
            jobs.append(create_job(name,g['case'],panel,build,role,selection));roles[name]=role
    old=read(e/'基准/controller.json')['files']['bin/SkulGym.dll']
    must(sha(d/'stage9b/bin/SkulGym.dll')==old,'original version')
    # suite.py handles build manifests only for non-stock suites. Verify both binaries from admission receipts as well.
    spec=dict(issued=stamp(),until=until,panel=panel,extra_design=sha(reg),implementation=mode,binaries={mode:reference,'stock':old},
         design=v['basis'],driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),
         jobs=jobs,roles=roles,choice=selection,basis={p.stem:sha(p)for p in files},purpose=v['scope'],
         audit={k:sha(here/k)for k in ('confirmation_panel.py','confirmation_review.py','service_review.py','decision_pass.py','journal_review.py',
             'journal_trial.py','split_review.py','verify_queries.py','common_work.py','press_contract.py')})
    save(e/'work'/(slug(key)+'.json'),spec)
    print('FROZEN',len(jobs),selection)
if __name__=='__main__':
    a=sys.argv
    if a[1]=='join':join(*a[2:6])
    elif a[1]=='register':register(*a[2:7],float(a[7]))
    else:raise ValueError('unknown operation')
