"""Reserve new engineering stimuli without changing any frozen study registration."""
from engine_run import *
import random

def reserve(label,blocked):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    base=e/'基准';design=read(base/'design02.json');ctrl=read(base/'controller.json')
    must(ctrl['identity']==design['program'],'agent identity')
    sys.path.insert(0,str(d/'stage9b'))
    from pilot.config import RunConfig
    from pilot.options import choose_tech
    seen=set(blocked)|{p['request']['seed']for p in design['cases'].values()}
    rng=random.Random('Unity engine external comparison v1')
    stages=list(range(-1,11))
    row_ids=[];cases={};seq=0;count=len(seen)
    for k in (0,1):
        for j,level in enumerate(stages):
            key=slug('%s_%02d'%(slug(label),seq))
            seq+=1
            seed=rng.randrange(1,2**30)
            must(seed not in seen,'draw collision; do not silently substitute')
            seen.add(seed)
            fixture='combat'if k==0 else'boss'
            chapter=1 if not k else [1,2,3,4,5][j%5]
            traits='none'if (j+k)%2==0 else'full'
            settings=RunConfig(difficulty='normal'if level<0 else f'dm{level}',traits=traits,chapter=chapter,start=fixture,
                       skip_story=False,fps=0,cleared_through=level-1 if level>=0 else None)
            req=settings.payload(seed);req['techMask']=choose_tech('all',level,'auto',req['clearedThrough']if level>=0 else None)
            must(req['difficulty']==level and req['seed']==seed and not req['rookie']and not req['skipStory'],'fixture')
            cases[key]=dict(request=req,wallet=dict(darkQuartz=0,unlocked=[],previous=None),type=fixture,practice=True)
            row_ids.append(key)
    rng.shuffle(row_ids)
    must(len(cases)==24 and set(cases).isdisjoint(design['cases']),'extra test starts')
    target=base/(label+'.panel.json')
    save(target,dict(cases=cases,order=row_ids,role='engineering only, no training data, no formal win rates',excluded=count,
         basis=sha(base/'design02.json'),controller=ctrl['identity'],kind='engineering-prefix',generator=sha(Path(__file__)),created=stamp(),
         protocol='Record a frozen behavior tape per new start, at most 7200 actual updates; two cold launches per condition with intact order inside balanced ABBA or BAAB blocks. Include natural ends. Report aggregate and onset/clock-conditioned sensitivities. No substitution of failed arms.'))
    print('FROZEN new disjoint engineering fixtures',len(cases),count,sha(target))

def collect(label,name,until):
    e=envroot('SKUL_EVIDENCE');q=e/'基准'/(slug(label)+'.panel.json')
    pilot=read(q);rows=[]
    must(time.time()<until<=time.time()+86400,'end')
    for case in pilot['order']:
        tag=slug('capture_'+case)
        must(not(e/'实验'/tag).exists(),'observation exists')
        rows.append([tag,'--mode','auto','--panel',label,'--case',case,'--build','stock','--frames','7200','--batch','960','--threads','0'])
    save(e/'work'/(slug(name)+'.json'),dict(jobs=rows,issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
       capacity=sha(here/'capacity.py'),design=pilot['basis'],panel=label,extra_design=sha(q),purpose='Previously reserved engineering stimuli, original sealed program, no evaluation metrics.'))
    print('FROZEN recording',name,len(rows))
