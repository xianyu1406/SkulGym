"""Lock an engineering comparison before observing its fresh 24 starts."""
from engine_run import *
from blocks import plan
from reserve import collect
from visible_audit import prepare as full_visibility

def lock(name,selection,config,decisions):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    panel=e/'基准'/(slug(name)+'.panel.json')
    spec=read(panel)
    must(len(spec['order'])==len(spec['cases'])==24 and spec['kind']=='engineering-prefix','conditions')
    must(len(set(spec['order']))==24 and not any((e/'实验'/('capture_'+k)).exists()for k in spec['order']),'already exposed')
    common=dict(LAB_CLOCK='wall',LAB_QUERY='off',LAB_INDEX='off',LAB_DETAIL='1',LAB_RANDOM='1',LAB_CALLBACKS='1',LAB_BOOT='off')
    baseline=dict(build='candidate01',jobs=0,settings=common)
    extra=dict(common,**config)
    for k in ('LAB_CLOCK','LAB_DETAIL','LAB_RANDOM','LAB_CALLBACKS'):must(extra[k]==common[k],'measurement invariants')
    must(set(config)<=set(['LAB_QUERY','LAB_INDEX','LAB_BOOT','LAB_BOOT_FIRST','LAB_BOOT_LAST','LAB_SLICE_NS']),'unregistered changes')
    must(extra['LAB_QUERY']in ('off','guarded')and extra['LAB_INDEX']in ('off','guarded')and 'off'in (extra['LAB_QUERY'],extra['LAB_INDEX']),'independent oracle')
    must(extra['LAB_BOOT']in ('off','bounded'),'title scope')
    if extra['LAB_BOOT']=='bounded':must(extra['LAB_BOOT_FIRST']=='30'and extra['LAB_BOOT_LAST']=='480','window')
    if 'LAB_SLICE_NS'in extra:must(extra['LAB_SLICE_NS']=='1000000','collector')
    candidate=dict(build='candidate01',jobs=1,settings=extra)
    signed=dict(at=stamp(),panel=name,register=sha(panel),notes=decisions,arms=[baseline,candidate],
         launcher=sha(here/'engine_run.py'),observer=sha(here/'block_review.py'),planner=sha(here/'blocks.py'),
         binary=sha(d/'builds/candidate01/bin/SkulGym.dll'),scope='engineering only: no deployment, no training, no win-rate assessment')
    save(e/'基准'/(slug(selection)+'.selection.json'),signed)
    print('LOCKED before recording',selection,len(spec['order']),candidate)

def comparison(selection,key,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');root=e/'基准'
    s=read(root/(slug(selection)+'.selection.json'))
    doc=root/(s['panel']+'.panel.json');p=read(doc)
    must(s['register']==sha(doc)and s['launcher']==sha(here/'engine_run.py')and s['binary']==sha(d/'builds/candidate01/bin/SkulGym.dll'),'selection changed')
    must(s['planner']==sha(here/'blocks.py')and s['observer']==sha(here/'block_review.py'),'analysis changes')
    trials=[]
    for name in p['order']:
        label='capture_'+name;loc=e/'实验'/label
        receipt=read(loc/'manifest.json');t=read(loc/'timing.json')
        must(receipt['start']>s['at']and receipt['case']==p['cases'][name],'locked before exposure')
        must(receipt['options']['build']=='stock'and t['frames']<=7200,'control program')
        must(read(loc/'preflight.json')['extra_panel']==s['register'],'extended conditions')
        trials.append((name,label,t['frames']))
    plan(key,'Prespecified fresh stimulus comparison '+selection+'. Log full and shortened input exposures separately. No future retuning on these starts.',
         s['arms'],trials,until,panel=s['panel'])
    print('PASS original starts',len(trials),sum(x[2]for x in trials))
