"""Measure equivalent, bounded CPU sample consumers without deploying a new model.
Re-use the actual training extraction and independent replay audit from the old benchmark.
"""
from engine_run import *
from async_wait_plan import arm
from trials import request
from pipeline_plan import review
from key_review import compare,ALL
from async_wait_review import decode
from scratch import recording_root
from time_review import table
from collections import Counter
import numpy as np

def conditions():
    base=dict(read(here/'research-profile.json')['baseline']['settings'],LAB_WARM='1',LAB_MEMORY='1')
    return [('candidate01',0,'sync',base),('polling03',1,'sync',arm('map')),
            ('polling03',1,'sync',arm('required')),('polling03',1,'overlap',arm('required'))]

def plan(label,until,micro=False):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');groups=conditions()
    controls=[('tree',7200),('castle',24000),('mirror',36000)]
    series=[];jobs=[]
    if micro:
        series=[('tree',4800,[2])]
    else:
        for j,(case,n)in enumerate(controls):
            order=[(i+j)%len(groups)for i in range(len(groups))]
            series.append((case,n,order+order[::-1]))
    for j,(case,n,order)in enumerate(series):
        for i,idx in enumerate(order):
            build,count,mode,settings=groups[idx]
            tag=slug(f'{label}_{j}_{i}_{idx}')
            jobs.append(['scratch',tag,case,str(n),build,str(count),mode,json.dumps(settings,separators=(',',':')),'512'])
    path=e/'work'/(slug(label)+'-versions.json')
    versions={t[0]:sha(d/'builds'/t[0]/'bin/SkulGym.dll')for t in groups}
    save(path,dict(versions=versions,cases=series,observer=sha(Path(__file__)),games=sha(e/'基准/design02.json'),
         forecast=sha(d/'stage9b/models/forecast.json'),verification=sha(here/'scratch_check.py'),analysis=sha(here/'pipeline_plan.py')))
    request(label,jobs,until,'Fresh real-time sample production and isolated RAM optimizer consumption. Preserve all failures and time. Only temporary parameter copies. Same frozen behavior, per-condition actual eligible throughput, same actions not assumed. Two independent runs per cell except smoke check. No score or writeback. '+sha(path))

def assess(label,out):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    p=e/'work'/(slug(label)+'-versions.json');q=read(p)
    meta=read(e/'work'/(label+'.json'))
    must(meta['purpose'].endswith(sha(p))and q['observer']==sha(Path(__file__)) and q['verification']==sha(here/'scratch_check.py')and
        q['analysis']==sha(here/'pipeline_plan.py') and q['games']==meta['design']and q['forecast']==sha(d/'stage9b/models/forecast.json'),'registered consumer')
    reports={};bad=[]
    for job in meta['entries']:
        t=job[1];home=e/'实验'/slug(t);slot=home/'slot01'
        must(read(slot/'admission.json')['dll']==q['versions'][job[4]],'library')
        x=read(home/'micro.json');n=x['frames'];cfg=json.loads(job[7])
        spec=read(home/'manifest.json')
        must(spec['options']['build']==job[4]and x['controller']==q['forecast']and spec['behavior']=='frozen','actor')
        layout=(slot/'meter-000.layout').read_text(encoding='utf-8-sig').splitlines()
        names=layout[0].split();a=np.memmap(slot/'meter-000.f64',dtype='<f8').reshape(-1,len(names))
        z=lambda k:a[:,names.index(k)].astype('i8')
        must(n==len(a),'rows')
        errors=Counter();pressure=0;peaks=0.
        for line in (home/'resources.jsonl').open('rb'):
            r=json.loads(line);pressure+=int(bool(r['pressure']))
            peaks=max(peaks,*[v['peak_private']for v in r['processes'].values()],0.)
        query=table(slot/'query-outcome-000.tsv')
        if 'inputClear'in names:
            obs=compare(z('held'),z('pressed'),z('released'),read(slot/'entry.json')['held'],z('inputClear'),z('inputBefore'),z('inputLast'))
            obs['binding']=(z('inputTime')!=z('unity'))|(z('inputSeen')!=ALL)|(z('inputEnabled')!=ALL)|(z('inputDuplicate')!=0)
            errors.update({k:int(v.sum())for k,v in obs.items()if v.any()})
            sites=read(d/'builds'/job[4]/'calls.json')['sequence']
            polls,delays=decode((slot/'pending-000.bin').read_bytes(),n,int(layout[1]),len(sites),cfg['LAB_REQUEST_PACE']=='pace')
            delay=sum(r['seconds']for r in delays if r['paced']and not r['covered'])
        else:delay=None
        if pressure or any(v for k,v in errors.items()if not k.startswith('raw_')):bad.append(t)
        reports[t]=dict(pressure=pressure,private_mib=peaks,issues=errors,net_pacing=delay,query=query,
          mask=sha(recording_root(slot,cfg)/'actions.bin'),sample=x['source_hash'],inputs=n,eligible=x['eligible'],seconds=x['active'])
    review(label,out)
    save(e/'核验'/out/'scope.json',dict(series=reports,not_qualified=bad,version=sha(p),output_weights_written=False,
       limits='A different amount of combat changes the eligible fraction. Time is from receiving the first active sample request through the final update. No policy feedback.'))
    print('CHECKED',len(reports),'quarantined',bad)
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]),'--micro'in sys.argv[4:])
    else:assess(*sys.argv[1:3])
