"""Does a directional dash follow current input, recent input, or orientation?

Small, fixed-control engine replication. No modifications to game behavior or
online inference. No prior trajectory is read by the running game.
"""
import itertools
import json
from pathlib import Path
import random
import sys
import time

import numpy as np

from engine_run import envroot,must,read,save,sha,slug,stamp
from engine_bench import knobs
from engine_only_review import inspect_one,projection
from turn_input import source,native,outcome,registered,version,exact,equal_reader

here=Path(__file__).resolve().parent
def treatments():
    return [(0,a,b)for a,b in itertools.product([-1,0,1],repeat=2)]+[(a,b,0)for a in [-1,1]for b in (-a,0)]
def predictions(seq,face):
    older,prior,actual=seq
    return dict(facing=face,current=actual or face,last=prior or face,recent=prior or older or face)
def input_sample(keys,t,seq):
    must(tuple(seq)in treatments() and t>=3 and len(keys)>=t+13 and not np.any(keys[t-3:t]),'lead')
    stream=keys[:t+13].copy()
    stream[t-2:t+1]=[{-1:1,0:0,1:2}[k]for k in seq]
    stream[t]|=32
    stream[t+1:]=0
    return stream
def observe(name,study,create=False):
    e,plan,ref,app=registered(study)
    record=e/'核验'/(slug(study)+'_turn.json')
    proof=read(record)
    must(proof['program']==ref['versions'][app] and proof['assignment']==sha(plan)and
         proof['parent']==ref['previous']and proof['parent']and proof['code']==version() and
         len(proof['cases'])==2 and all(z['comparable']for z in proof['cases'].values()),'prior assessment')
    cfg=dict(knobs(app,{}),LAB_ACTION_AUDIT='1')
    sink=e/'实验'/(slug(name)+'_inputs')
    if create:sink.mkdir()
    o={c:source(c)for c in sorted(proof['cases'])}
    order=list(itertools.product(o,treatments()))
    random.Random('Select prior input against visible orientation 1').shuffle(order)
    jobs=[];slots=[]
    for j,(c,seq)in enumerate(order):
        label=slug('%s_%02d'%(name,j));src,keys=o[c];t=src['at'];data=input_sample(keys,t,seq)
        f=sink/(label+'.bin')
        if create:
            with f.open('xb')as w:w.write(data.tobytes())
        must(f.read_bytes()==data.tobytes(),'stored input')
        slots.append(dict(label=label,case=c,t=t,directions=list(seq),tape=sha(f)))
        jobs.append([label,'--case',c,'--mode','engine','--threads','1','--build',app,
            '--frames',str(len(data)),'--batch','960','--extra',json.dumps(cfg,separators=(',',':')),
            '--tape','@runs/'+sink.name+'/'+f.name])
    return dict(code=sha(Path(__file__)),driver=ref['driver'],guard=ref['guard'],capacity=ref['capacity'],
       design=ref['design'],versions=ref['versions'],previous=dict(name=study,study=sha(record)),
       jobs=jobs,slots=slots)
def plan(name,study,until):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json')
    must(not p.exists() and time.time()<until<=time.time()+86400,'enrollment')
    spec=observe(name,study,True)
    save(p,dict(spec,issued=stamp(),until=until))
    print('ENROLLED',name,len(spec['slots']))
def verify(name):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(name)+'.json');spec=read(p)
    src=spec['previous']['name']
    must(spec==dict(observe(name,src),issued=spec['issued'],until=spec['until']),'protocol')
    return e,p,spec,read(e/'核验'/(src+'_turn.json'))
def review(name):
    e,p,s,design=verify(name);book=e/'work'/(name+'-receipts')
    program,=s['versions'].values();records=[];summary={}
    must(sha(p)==read(book/'protocol.json')['protocol'],'enrollment')
    def back(row):
        folder=e/'实验'/row['role']['label']/'slot01'
        must(row['native']==sha(folder/'dash-window.bin')and row['meter']==sha(folder/'meter-000.f64'),'source')
        from evidence import Trace
        v=Trace(folder)
        return v,native(v)
    for job,cell in zip(s['jobs'],s['slots']):
        k=cell['label'];q=cell['directions'];c=cell['case'];t=cell['t']
        folder=e/'实验'/k;ticket=book/(k+'.json');r=read(ticket)
        must(r['exit']==0 and len(r['hashes'])==4 and all(sha(folder/a)==b for a,b in r['hashes'].items()),'receipt')
        tape=e/'实验'/(name+'_inputs')/(k+'.bin');config=read(folder/'manifest.json')
        must(sha(tape)==cell['tape']==config['options']['tape']['sha']and
          config['options']['extra']==json.loads(job[job.index('--extra')+1]),'assignment')
        metrics,ts=inspect_one(folder,tape,program,1,t+13);view,=ts
        must(metrics['finished']and not metrics['alarms']and not metrics['page_growth']and view.num==t+13,'complete')
        a=native(view)
        earlier=design['cases'][c]['rows']
        pre=next(row for row in earlier if row['role']['lead']==0 and row['role']['dash']and row['role']['direction']==1)
        old,b=back(pre)
        cut=t-2+next((i for i,d in enumerate(q)if d),2)
        state=exact(old,view,cut);extra=equal_reader(b,a,cut+1)
        match=[row for row in earlier if row['role']['sha']==cell['tape']]
        must(len(match)<=1,'duplicate')
        replicated=None
        if match:
            other,v=back(match[0])
            replicated=projection(view,other)['equivalent']and not equal_reader(a,v,t+13)
        sample=outcome(a,view,t,1)
        valid=not(state or extra or metrics['lanes'][0]['exceptions']) and replicated is not False and sample['body']
        dx=sample['displacement']['root'][1]
        resolved=valid and sample['available']>0 and not sample['already']and sample['before'] in (-1,1) and abs(dx)>=.25 and all(
             sample['start'][k]==1 for k in ('running','evading'))
        pred=predictions(q,sample['before']);label=(1 if dx>0 else -1) if resolved else None
        records.append(dict(cell=cell,prefix=cut,metrics=metrics,state=state,extra=extra,replicated=replicated,
          checked=valid,usable=resolved,outcome=sample,predictions=pred,result=label,authority=sha(ticket),native=sha(view.slot/'dash-window.bin')))
        print(c,q,sample['before'],label,valid,replicated)
    for c in design['cases']:
        subset=[x for x in records if x['cell']['case']==c];used=[x for x in subset if x['usable']]
        bases=list(predictions([1,0,1],1));contrast={}
        for i,j in itertools.combinations(bases,2):
            pairs=[x for x in used if x['predictions'][i]!=x['predictions'][j]]
            contrast[i+'_'+j]=dict(n=len(pairs),wins={a:sum(t['result']==t['predictions'][a]for t in pairs)for a in (i,j)})
        summary[c]=dict(total=len(subset),verified=sum(t['checked']for t in subset),
          replicated=sum(t['replicated']is True for t in subset),usable=len(used),
          hits={a:sum(x['result']==x['predictions'][a]for x in used)for a in bases},disjoint=contrast)
        print(c,summary[c]['hits'],len(used))
    dst=e/'核验'/(name+'_history.json')
    data=dict(program=program,method=sha(Path(__file__)),study=sha(p),prior=s['previous'],rows=records,summary=summary,
       scope='Two repeated practice encounters with the starting character. Readiness and recent keys do not establish universal control or task returns.')
    if dst.exists():must(json.loads(json.dumps(data))==read(dst),'repeat')
    else:save(dst,data)
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(*sys.argv[2:4],float(sys.argv[4]))
    else:review(sys.argv[1])
