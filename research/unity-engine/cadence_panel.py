"""Prospective castle starts and a matched comparison of asynchronous load pacing."""
from engine_run import *
from itertools import permutations
import random
BUILD='cadence01'
N=7680

def seeds_from(data,label=''):
    if isinstance(data,dict):
        for name,q in data.items():yield from seeds_from(q,name)
    elif isinstance(data,list):
        for v in data:yield from seeds_from(v,label)
    elif type(data)is int and 'seed'in label.lower():yield data

def options(arm):
    base=read(here/'research-profile.json')['timing']['settings']
    result=dict(base,LAB_MEMORY='1',LAB_WARM='1',LAB_CONTINUITY='both',LAB_UNSCALED_CARRY='1')
    if arm=='pace':
        result.update(LAB_PACE='60',LAB_CLOCK='wall',LAB_CONTINUITY='none',LAB_UNSCALED_CARRY='0',LAB_WAIT_FOR='observe')
    elif arm=='map':result.update(LAB_WAIT_FOR='map')
    elif arm!='load':raise ValueError('unknown clock pacing')
    return result

def launch(tag,panel,name,arm,tape=None):
    a=[slug(tag),'--case',slug(name),'--panel',panel,'--mode','full'if tape else 'auto',
       '--build',BUILD,'--frames',str(N),'--threads','1','--batch','960',
       '--extra',json.dumps(options(arm),separators=(',',':'))]
    if tape:a+=['--tape',tape]
    return a

def header(panel,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    must(time.time()<until<=time.time()+86400,'finite deadline')
    return dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
       capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),panel=panel,extra_design=sha(e/'基准'/(panel+'.panel.json')),
       versions={BUILD:sha(d/'builds'/BUILD/'bin/SkulGym.dll')},planner=sha(Path(__file__)),analysis=sha(here/'cadence_review.py'))

def reserve(panel,key,until,exclude):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');base=e/'基准'
    design=read(base/'design02.json');ctrl=read(base/'controller.json')
    must(ctrl['identity']==design['program'],'agent')
    sys.path.insert(0,str(d/'stage9b'))
    from pilot.config import RunConfig
    from pilot.options import choose_tech
    rng=random.Random('Unity cadence study, reference and selective pacing 01')
    seen=set(exclude)|set(seeds_from(design))
    for p in base.glob('*.panel.json'):seen.update(seeds_from(read(p)))
    count=len(seen);cases={};groups=[]
    patterns=list(permutations(['pace','load','map']));rng.shuffle(patterns)
    for j,(level,traits)in enumerate([(-1,'none'),(0,'full'),(4,'none'),(7,'full'),(10,'none'),(-1,'full')]):
        q=slug(panel+'_'+str(j));seed=rng.randrange(1,2**30)
        must(seed not in seen,'seed collision');seen.add(seed)
        options0=RunConfig(difficulty='normal'if level<0 else 'dm'+str(level),traits=traits,
             chapter=1,start='castle',skip_story=False,fps=0,cleared_through=level-1 if level>=0 else None)
        req=options0.payload(seed)
        req['techMask']=choose_tech('all',level,'auto',req['clearedThrough']if level>=0 else None)
        cases[q]=dict(request=req,wallet=dict(darkQuartz=0,unlocked=[],previous=None),type='castle',practice=False)
        groups.append(dict(case=q,difficulty=level,traits=traits,source='capture_'+q,sequence=patterns[j]+tuple(reversed(patterns[j]))))
    rng.shuffle(groups)
    path=base/(slug(panel)+'.panel.json');spec=dict(cases=cases,groups=groups,excluded=count,created=stamp(),frames=N,
        basis=sha(base/'design02.json'),controller=ctrl['identity'],kind='engineering-prefix',generator=sha(Path(__file__)),
        goal='Near-real-time instrumentation and matched replay. Preserve unknown game states, tears and censored episodes. No policy tuning or scored outcomes.',
        rule='One autonomous paced action capture per start. Replay pace, load and map twice, using all six permutations of a three-condition sequence followed by reversal. Report with 6 independent starts, first room-2 transition, raw stage progress, flags, action confirmation, core and timing disagreement, reset and wall speed. Compare map with load including own variation. Pacing is a separate condition from rendering or the variable native clock.')
    save(path,spec)
    study=header(panel,until)
    study.update(jobs=[launch(a['source'],panel,a['case'],'pace')for a in groups],purpose=spec['rule'])
    save(e/'work'/(slug(key)+'.json'),study)
    print('FROZEN autonomous sample',panel,len(cases),'excluded',count)

def replay(panel,key,capture,until):
    e=envroot('SKUL_EVIDENCE');cfg=e/'基准'/(slug(panel)+'.panel.json')
    spec=read(cfg);p=header(panel,until)
    origin=e/'work'/(slug(capture)+'.json');rec=read(origin)
    must(rec['extra_design']==sha(cfg)and rec['planner']==p['planner']and rec['analysis']==p['analysis']and rec['versions']==p['versions'],'allocations frozen')
    jobs=[];input_sha={};roles={}
    for j,g in enumerate(spec['groups']):
        case=g['case'];source=g['source'];home=e/'实验'/source
        profile=read(home/'manifest.json');s=read(home/'safety.json')
        must(s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged']and not s['faults'],'capture')
        actual=read(home/'timing.json')['frames']
        must(profile['case']==spec['cases'][case]and 0<actual<=N,'capture extent')
        if actual<N:must(read(home/'slot01/e000/result.json')['terminal']!='budget','short budget')
        tape=source+'/slot01/sample-000/actions.bin'
        must((e/'实验'/tape).stat().st_size==4*actual,'input length')
        for i,arm in enumerate(g['sequence']):
            label=slug(key+'_'+str(j)+'_'+str(i))
            roles[label]=arm
            jobs.append(launch(label,panel,case,arm,'@runs/'+tape))
            jobs[-1][jobs[-1].index('--frames')+1]=str(actual)
            input_sha[label]=sha(e/'实验'/tape)
    p.update(capture=sha(origin),capture_name=capture,jobs=jobs,input_sha=input_sha,roles=roles,purpose=spec['rule'])
    save(e/'work'/(slug(key)+'.json'),p)
    print('FROZEN matched replay',len(jobs))
if __name__=='__main__':
    if sys.argv[1]=='replay':replay(*sys.argv[2:5],float(sys.argv[5]))
