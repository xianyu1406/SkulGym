"""Precommit a narrow action study on new engineering starts.
Every game is a private, disposable client. Policy outputs and weights are frozen.
Only an offline copy of an observed control tape may omit one contiguous dash press.
"""
from engine_run import *
from async_wait_plan import arm
from cadence_panel import seeds_from
from decision_pass import expose,strict_int,prepare
from time_review import Trace
from split_review import delivery
from service_review import service
import gzip,random,hashlib,numpy as np

HORIZONS=(12,24,60,180)
CAP=2400
DASH=32

def timeline():
    return dict(arm('required'),LAB_JSON='1')
def versions():
    return {k:sha(here/k)for k in ('dash_study.py','dash_effect.py','prefix_gate.py','async_wait_plan.py','service_review.py',
        'split_review.py','key_review.py','decision_pass.py','fidelity.py','evidence.py')}
def header(build,panel,until):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');b=d/'builds'/slug(build)
    v=read(b/'manifest.json');q=read(b/'calls.json')
    must(time.time()<until<=time.time()+86400 and v['controller']==sha(e/'基准/controller.json'),'study boundary')
    must(q['library']==v['dll']==sha(b/'bin/SkulGym.dll')and all(sha(b/'src'/k)==m for k,m in v['sources'].items()),'session build')
    return dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),
       design=sha(e/'基准/design02.json'),versions={build:v['dll']},audit=versions(),jobs=[],roles={},input_sha={},
       controller=v['controller'],panel=panel,extra_design=sha(e/'基准'/(slug(panel)+'.panel.json')))
def command(label,case,build,panel,n,src=None):
    cmd=[slug(label),'--mode','auto'if not src else'full','--build',slug(build),'--panel',slug(panel),'--case',slug(case),
      '--frames',str(n),'--batch','960','--threads','1','--extra',json.dumps(timeline(),separators=(',',':'))]
    if src:cmd+=['--tape',str(src)]
    return cmd
def reserve(panel,tag,build,until,blocked):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');base=e/'基准'
    h=base/(slug(panel)+'.panel.json');target=e/'work'/(slug(tag)+'.json')
    must(not h.exists()and not target.exists(),'fresh labels')
    design=read(base/'design02.json')
    seen=set(blocked)|set(seeds_from(design))
    for p in base.glob('*.panel.json'):seen.update(seeds_from(read(p)))
    initial=len(seen)
    sys.path.insert(0,str(d/'stage9b'))
    from pilot.config import RunConfig
    from pilot.options import choose_tech
    rng=random.Random('Frozen action opportunity panel 2026 experiment 1')
    cases={};order=[];options={}
    for stage in range(6):
        for j in range(2):
            k=slug(f'{panel}_{stage}_{j}');seed=rng.randrange(1,2**30)
            must(seed not in seen,'seed collision; do not resample');seen.add(seed)
            difficulty=(-1,10)[j];traits=('full','none')[(j+stage)%2]
            scene='combat'if stage==0 else'boss'
            cfg=RunConfig(difficulty='normal'if j==0 else'dm10',traits=traits,chapter=stage or 1,start=scene,
                  skip_story=False,fps=0,cleared_through=9 if j else None)
            req=cfg.payload(seed);req['techMask']=choose_tech('all',difficulty,'auto',req['clearedThrough']if j else None)
            must(req['difficulty']==difficulty and not req['rookie']and not req['skipStory']and req['seed']==seed,'profile')
            cases[k]=dict(request=req,type=scene,practice=True,wallet=dict(darkQuartz=0,unlocked=[],previous=None))
            order.append(k);options[k]=dict(difficulty=difficulty,traits=traits,chapter=stage or 1,scene=scene)
    rng.shuffle(order)
    for i,k in enumerate(order):
        pair=['keep','omit']if i%2==0 else['omit','keep']
        options[k]['sequence']=pair+pair[::-1]
    purpose='First real defensive dash edge while ready in combat, not in an existing dash, at index 30 through 2220. No selection by subsequent damage. Reproduction plus omission of only the contiguous dash bit at that index. Require identical observed prefix, random state, physics, input and mapped full pre-action observations, including the decision point, to interpret endpoints. Replicated unaltered tapes must also agree through each measurement horizon. Keep failed matches, absent actions and censoring. No training, intervention in the acting policy, or win-rate interpretation.'
    save(h,dict(created=stamp(),cases=cases,order=order,options=options,kind='engineering-prefix',role='local defensive action and fidelity only',
       basis=sha(base/'design02.json'),controller=design['program'],excluded=initial,code=versions(),purpose=purpose,
       horizons=HORIZONS,principal=60,measures=['cumulative damage taken','remaining HP','gross progress damage','attack action frames','dash action frames']))
    v=header(build,panel,until)
    for i,k in enumerate(order):
        label=slug(f'{tag}_{i}')
        v['jobs'].append(command(label,k,build,panel,CAP));v['roles'][label]='observe'
    v.update(purpose=purpose)
    save(target,v);print('REGISTERED',len(cases),initial,sha(h))
def ledger(t):
    src=t.recording
    hdr=read(src/'planmeta.json');fields=hdr['columns'].split()
    with gzip.open(src/'ledger.bin.gz','rb')as s:mat=np.frombuffer(s.read(),'<f4').reshape(-1,len(fields))
    must(len(mat)==t.num and len(set(fields))==len(fields)==hdr['width'],'journal shape')
    must(np.array_equal(mat[:,fields.index('frame')],np.arange(t.num)),'journal order')
    return {k:mat[:,j]for j,k in enumerate(fields)}
def eligible(ready,live,sent,defense,action,pressed):
    ix=np.arange(len(ready))
    return (expose(live)['fighting']&((ready&1)!=0)&((sent&DASH)!=0)&(defense==1)&(action!=1)&
       ((pressed&DASH)!=0)&(ix>=30)&(ix<=CAP-max(HORIZONS)))
def suppress(v,k):
    # Only the observed button interval. No extra presses or fallback actions.
    must(0<k<len(v)and v[k]&DASH and not v[k-1]&DASH,'must start a new dash')
    j=k
    while j<len(v)and v[j]&DASH:j+=1
    out=v.copy()
    out[k:j]&=~DASH
    must(np.array_equal(np.flatnonzero((out^v)!=0),np.arange(k,j))and np.all((out^v)[k:j]==DASH),'mask intervention')
    return out,j
def select(t):
    x=ledger(t)
    a=lambda k:strict_int(x[k])
    must(np.array_equal(a('sent'),t('mask'))and np.array_equal(t('mask'),t('proposed')),'autonomous source')
    yes=eligible(a('ready'),a('live'),a('sent'),a('defensive'),a('action'),strict_int(t('pressed')))
    events=np.flatnonzero(yes)
    if not len(events):return dict(count=0,index=None)
    k=int(events[0]);data={k0:float(x[k0][k])for k0 in (
        'live','ready','action','sent','defensive','hp','cap','shield','taken','damage','threat','urgency','raw','calibrated','short9','risk',
        'geometry','trajectory','riskBid','guardBid','impactPick','source','veto','nRisk','nForecast','nGuard','nImpact','nTransit','riskAllowed','plannedGuard','hardDelay')}
    must(all(math.isfinite(v)for v in data.values()),'finite decision readings')
    return dict(count=len(events),index=k,decision=data)
def checked_source(tag,cmd,s):
    e=envroot('SKUL_EVIDENCE');p=e/'实验'/slug(cmd[0]);h=p/'slot01';t=Trace(h)
    v,_=service(p);scores=prepare(h)
    must(v['programs']==[s['versions'][t.spec['options']['build']]]and v['controlled_inputs']==v['callback_count']==t.num,'frozen program')
    must(t.witness.is_file()and t.spec['options']['extra']==timeline()and t.end['mode']=='auto','full autonomous evidence')
    issues=delivery(t);bad=any(val for k,val in issues.items()if not k.startswith('raw_'))
    checks=dict(unresolved=bad,query=v['sentinels']['query_faults'],pressure=v['resources']['pressure'],delivery=not scores['terminal_connected']or any(scores['issues'].values())or any(scores['alignment'].values()))
    pick=select(t)
    record=dict(source=cmd[0],case=t.spec['options']['case'],frames=t.num,terminal=t.end['terminal'],receipt=scores['ledger'],selected=pick,
        tape=scores['control_path'],witness=sha(t.witness),meter=sha(h/'meter-000.f64'),checks=checks)
    return t,record
def replay(prior,tag,until):
    e=envroot('SKUL_EVIDENCE');q=e/'work'/(slug(prior)+'.json');s=read(q);spec=e/'基准'/(s['panel']+'.panel.json')
    must(s['audit']==versions() and s['extra_design']==sha(spec),'preregistered methods')
    panel=read(spec);build=next(iter(s['versions']));v=header(build,s['panel'],until)
    must(v['versions']==s['versions'],'identity')
    notes=[];pool=e/'work'/(slug(tag)+'-tapes');pool.mkdir()
    for i,cmd in enumerate(s['jobs']):
        t,note=checked_source(prior,cmd,s);notes.append(note);k=note['selected']['index']
        case=panel['order'][i];must(case==note['case'],'order')
        if k is None or any(note['checks'].values()):continue
        end=min(t.num,k+max(HORIZONS))
        original=t('mask')[:end].astype('<i4');alternative,j=suppress(original,k)
        note.update(stop=j,end=end,runs=[])
        sources={}
        for mode,keys in [('keep',original),('omit',alternative)]:
            file=pool/(case+'_'+mode+'.bin')
            with file.open('xb')as f:f.write(keys.tobytes())
            sources[mode]=file
        for r,mode in enumerate(panel['options'][case]['sequence']):
            key=slug(f'{tag}_{i}_{r}');path=sources[mode]
            v['jobs'].append(command(key,case,build,s['panel'],end,path))
            v['roles'][key]=mode;v['input_sha'][key]=sha(path);note['runs'].append(key)
    v.update(purpose=s['purpose'],source=sha(q),inputs=notes)
    save(e/'work'/(tag+'.json'),v);print('LOCKED',len(notes),len(v['jobs']),[x['selected']['index']for x in notes])
if __name__=='__main__':replay(sys.argv[1],sys.argv[2],float(sys.argv[3]))
