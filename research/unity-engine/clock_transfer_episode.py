"""Re-use the ordinary clock instrument verbatim at a separate engineering start.

Only a private copy is staged. Requested and applied controls, cold states,
counters, reference streams, resource policies and program digests are checked.
"""
import json
import hashlib
import shutil
import os
from pathlib import Path
import time
import sys
from statistics import median

home=Path(__file__).resolve().parent
WORK=12000
SOURCE='map_time27'
REPLAY='fade_cross27_02'

def require(ok,why):
    if not ok:raise ValueError(why)
def load(f):return json.loads(f.read_bytes())
def digest(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def valid(k):
    require(k.isascii()and k.replace('_','').isalnum(),'name')
    return k
def reference(e):
    root=e/'work';job=root/(SOURCE+'.json');report=e/'核验'/(SOURCE+'_mapwait.json')
    q=load(job);r=load(report);files={**q['methods'],**q['code'],**q['sources']}
    require(r['technical'] and r['program']==q['program'] and q['role']=='mapwait' and
      r['source']==digest(job) and r['launch']==files['actor_study.py'] and len(r['rows'])==6,'reference')
    return q,files,dict(report=digest(report),assignment=digest(job))
def deploy(name,prior):
    e=Path(os.environ['SKUL_EVIDENCE']).resolve();area=e/'work';root=area/valid(prior);dest=area/valid(name)
    old,files,identity=reference(e)
    require(dest.resolve().parent==area and root.resolve()==root and
            all(digest(root/k)==v for k,v in files.items()),'package')
    manifest=load(root/'source.json')
    # Verify the initial deployment, including subsequently documented study-only adapters.
    edits={**manifest['overlay'],**load(root/'timing-source.json')['edits']}
    edits['player_overlay.py']=load(root/'map-source.json')['version']
    originals={**manifest['reference'],**edits}
    for key in ('map-source.json','timing-source.json','source.json'):originals[key]=digest(root/key)
    require(all((root/file).resolve().is_relative_to(root)and digest(root/file)==stamp
        for file,stamp in originals.items()),'all scripts')
    dest.mkdir()
    for k,v in originals.items():
        t=dest/k;t.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(root/k,t)
        require(digest(t)==v,'copy')
    require(not(dest/Path(__file__).name).exists(),'new tool')
    shutil.copyfile(Path(__file__),dest/Path(__file__).name)
    readback=dict(implementation=digest(Path(__file__)),identity=identity,replicated=len(originals))
    with (dest/'replicated.json').open('x',encoding='utf8')as f:json.dump(readback,f)
    print('READY',len(originals),old['program'][:12])

def bundle(tag,write):
    from player_overlay import recheck,methods,settings
    from actor_query_trial import scope
    from actor_study import binding
    from engine_run import Guard,dataclasses
    e=Path(os.environ['SKUL_EVIDENCE']).resolve()
    old,files,identity=reference(e);seal=load(home/'replicated.json')
    base,meta=recheck(old['build'])
    require(seal['implementation']==digest(Path(__file__)) and seal['identity']==identity and
        all(digest(home/k)==v for k,v in files.items())and meta['dll']==old['program']and
        digest(base/'manifest.json')==old['material'] and old['methods']==methods('mapwait')and
        old['guard']==dataclasses.asdict(Guard())and old['sources']==scope()and old['code']==binding() and
        old['design']==digest(e/'基准/design02.json')and old['controller']==digest(e/'基准/controller.json'),'unchanged launcher')
    baseline=e/'核验/fade_cross27_transitions.json'
    anchor=load(baseline)
    record=next(x for x in anchor['rows']if x['measurement']['label']==REPLAY)
    proof=e/'work/fade_cross27-receipts'/(REPLAY+'.verified.json')
    tape=e/'实验'/REPLAY/'slot01/actions.bin'
    require(anchor['approved']and record['measurement']['evidence']==digest(proof)and record['case']=='mirror'and
        load(proof)['measurement']['actions.bin']==digest(tape)and record['measurement']['frames']>=WORK,'historical sequence')
    scenario=load(e/'基准/design02.json')['cases']['mirror']
    require(load(tape.parents[1]/'manifest.json')['case']==scenario,'scenario')
    sample=e/'实验'/(valid(tag)+'_sequence')/'buttons.bin'
    raw=tape.read_bytes()[:WORK*4]
    if write:
        sample.parent.mkdir()
        with sample.open('xb')as z:z.write(raw)
    require(len(raw)==WORK*4 and sample.read_bytes()==raw,'first commands')
    jobs=[]
    for i,entry in enumerate(old['allocation']):
        jobs.append(dict(entry,label=valid(f'{tag}_{i:02d}'),case='mirror',initial=scenario,frames=WORK))
    require([s['variant']for s in jobs]==['reference','both','map','map','both','reference'],'order')
    data={k:v for k,v in old.items()if k not in ('issued','until','tag','allocation','stage','prior','parameters')}
    data.update(tag=tag,stage='transfer',prior=SOURCE,allocation=jobs,parameters=dict(anchor=digest(baseline),receipt=digest(proof),
        stream=digest(sample),origin=digest(tape),protocol=identity,script=digest(Path(__file__))))
    for role in jobs:settings(data,role,e)
    return data

def plan(tag,expires):
    from engine_run import save,stamp
    p=Path(os.environ['SKUL_EVIDENCE'])/'work'/(valid(tag)+'.json')
    require(not p.exists()and time.time()+1500<expires<=time.time()+86400,'registration')
    data=bundle(tag,True)
    save(p,dict(data,until=expires,issued=stamp()))
    print('REGISTERED',data['program'],WORK,len(data['allocation']))
def validate(tag):
    e=Path(os.environ['SKUL_EVIDENCE']);p=e/'work'/(valid(tag)+'.json');s=load(p)
    require(s==dict(bundle(tag,False),issued=s['issued'],until=s['until']),'conditions')
    return e,p,s

def screen(groups):
    def get(name):return [a['crossing']for a in groups[name]]
    values={k:get(k)for k in ('reference','both','map')}
    require(all(len(t)==2 for t in values.values()),'pairs')
    if any(None in z for z in values.values()):return dict(valid=False,improved=False,values=values)
    center=median(values['reference'])
    errors={name:[abs(x-center)for x in group] for name,group in values.items()}
    return dict(valid=True,values=values,center=center,distances=errors,
          improved=all(m<b for m,b in zip(errors['map'],errors['both'])))

def review(tag):
    from actor_query_trial import detail
    from actor_review import audit,load_actor
    from player_overlay import settings
    from map_cadence import measure,conclude
    from engine_run import save
    e,p,q=validate(tag);book=e/'work'/(tag+'-receipts')
    started=load(book/'protocol.json')
    require(started['study']==digest(p)and started['launcher']==digest(home/'actor_study.py'),'launch')
    rows=[]
    for i,v in enumerate(q['allocation']):
        k=v['label'];s=audit(tag,i);z=detail(tag,i);f=e/'实验'/k/'slot01'
        require(s==load(book/(k+'.verified.json'))and z==load(book/(k+'.query.json'))and
            load(f.parent/'manifest.json')['options']['extra']==settings(q,v,e),'identity')
        a=measure(v,f,load_actor(f),q)
        rows.append(dict(label=k,arm=v['variant'],case=v['case'],measurement=z,resources=s['safety'],data=a))
    summary=conclude(e,q,rows)
    verdict=screen(summary['cohorts'])
    valid=all(t['measurement']['passed'] and t['measurement']['terminal']!='stop'for t in rows)
    obj=dict(technical=valid,rows=rows,summary=summary,source=digest(p),program=q['program'],method=digest(Path(__file__)),
         verdict=verdict,scope='Comparison of the first transfer at one previously observed mirror start. A local benefit cannot authorize deployment.')
    target=e/'核验'/(tag+'_reuse.json')
    if target.exists():require(json.loads(json.dumps(obj))==load(target),'repeat')
    else:save(target,obj)
    print('VERIFIED',valid,verdict)
if __name__=='__main__':
    if sys.argv[1]=='deploy':deploy(*sys.argv[2:4])
    elif sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]))
    else:review(sys.argv[1])
