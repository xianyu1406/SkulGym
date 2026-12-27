"""Turn and dash timing in a private, fixed-input Unity process.

Counterfactuals vary only legal key masks. All actions, clocks, movement and
collisions run in the game. Exact prefix verification precedes comparison.
"""
import itertools
import json
import random
import sys
import time
from pathlib import Path

import numpy as np

from action_availability import SOURCES,FIELDS,bind,confirm,instrumentation
from build_cadence import rewrite
from build_engine_only import build
from build_probe import after
from engine_bench import knobs
from engine_only_review import inspect_one,projection
from engine_run import envroot,must,read,sha,save,slug,stamp
from evidence import GROUPS,KEYS,Trace

here=Path(__file__).resolve().parent
NATIVE=FIELDS+['face','root','foot','body']
def version():
    return dict(parent=confirm(),code=sha(Path(__file__)),trace=sha(here/'evidence.py'),
                runtime=sha(here/'engine_only_review.py'),inputs=sha(here/'engine_bench.py'))
def add_readout(folder):
    instrumentation(folder)
    rewrite(folder/'src/ActionAvailability.cs',lambda s:after(s,'sink.Write(remain);','''
            int face=p==null?0:(p.lookingDirection==Character.LookingDirection.Left?-1:1);
            bool valid=p!=null&&p.collider!=null;
            sink.Write(face);
            sink.Write(p==null?0f:p.transform.position.x);
            sink.Write(valid?p.collider.bounds.center.x:0f);
            sink.Write(valid?1:0);'''))
def compile_lab(tag):
    d=build(tag,add_readout,('AgentLink.cs','ClockEpoch.cs','BenchCore.cs','ActionAvailability.cs'),version())
    print('BUILT',sha(d/'bin/SkulGym.dll'))

def source(case):
    ref=bind(case);e=envroot('SKUL_EVIDENCE')
    keys=np.fromfile(e/'实验'/ref['name']/'slot01/actions.bin',dtype='<i4')
    t=int(np.flatnonzero(keys&32)[0])
    must(3<=t and t+13<=len(keys) and not np.any(keys[t-3:t]),'first dash history')
    return dict(ref,at=t),keys

def masks(keys,t,direction,lead,dash):
    must(direction in (-1,1) and 0<=lead<=3 and 3<=t and t+13<=len(keys),'design')
    stream=keys[:t+13].copy()
    key=1 if direction<0 else 2
    stream[t-lead:t+1]=key
    if dash:stream[t]|=32
    stream[t+1:]=0
    return stream

def roles(cases,trial):
    if not trial:return [dict(case=k)for k in (*cases,*reversed(cases))]
    p=[dict(case=c,direction=d,lead=h,dash=b)for c,d,h,b in itertools.product(cases,[-1,1],range(4),[False,True])]
    random.Random('engine turn versus held, sealed order 1').shuffle(p)
    return p

def protocol(name,app,previous,write):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    h=d/'builds'/slug(app);meta=read(h/'engine-only.json')
    must(meta['program']==sha(h/'bin/SkulGym.dll') and meta['extension']==version(),'program')
    cases=list(SOURCES);parent=None
    if previous:
        p=e/'核验'/(slug(previous)+'_turn.json');v=read(p)
        must(v['parent'] is None and v['code']==version() and v['program']==meta['program'],'parent')
        cases=[c for c in cases if v['cases'][c]['pass_calibration']]
        must(cases,'no authorization')
        parent=dict(tag=previous,record=sha(p))
    tasks=roles(cases,parent is not None)
    store=e/'实验'/(slug(name)+'_inputs')
    if write:store.mkdir()
    origins={c:source(c) for c in cases}
    cfg=dict(knobs(app,{}),LAB_ACTION_AUDIT='1')
    jobs=[]
    for i,x in enumerate(tasks):
        label=slug('%s_%02d'%(name,i));c=x['case'];o,keys=origins[c];t=o['at'];file=store/(label+'.bin')
        data=masks(keys,t,x['direction'],x['lead'],x['dash']) if parent else keys[:t+13]
        if write:
            with file.open('xb')as f:f.write(data.tobytes())
        must(file.read_bytes()==data.tobytes(),'input')
        x.update(label=label,t=t,sha=sha(file))
        jobs.append([label,'--case',c,'--mode','engine','--threads','1','--build',app,
              '--frames',str(len(data)),'--batch','960','--extra',json.dumps(cfg,separators=(',',':')),
              '--tape','@runs/'+store.name+'/'+file.name])
    return dict(driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),
       design=sha(e/'基准/design02.json'),versions={app:meta['program']},code=version(),previous=parent,
       origins={c:o[0]for c,o in origins.items()},tasks=tasks,jobs=jobs)
def plan(name,app,expires,previous=None):
    f=envroot('SKUL_EVIDENCE')/'work'/(slug(name)+'.json')
    must(time.time()<expires<=time.time()+86400 and not f.exists(),'enrollment')
    v=protocol(name,app,previous,True)
    save(f,dict(v,issued=stamp(),until=expires))
    print('ENROLLED',len(v['jobs']),[(c,o['at'])for c,o in v['origins'].items()])
def registered(name):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(name)+'.json');v=read(f)
    app,=v['versions'];prev=v['previous']
    q=protocol(name,app,prev['tag']if prev else None,False)
    must(dict(q,issued=v['issued'],until=v['until'])==v,'registration')
    return e,f,v,app

def native(t):
    file=t.slot/'dash-window.bin'
    q=np.fromfile(file,dtype=[(k,'<f4'if k in ('remain','root','foot')else'<i4')for k in NATIVE])
    must(len(q)==t.num and np.array_equal(q['tick'],np.arange(t.num)) and
        np.array_equal(q['unity'],t('unity')) and all(np.all(np.isfinite(q[k]))for k in NATIVE),'samples')
    must(all(np.all(np.isin(q[k],(-1,0,1)))for k in ('face','evading','invulnerable')) and
        np.all(np.isin(q['body'],(0,1))) and np.all((q['actions']>=q['usable'])&(q['usable']>=0)&
        (q['actions']>=q['running'])&(q['running']>=0)),'observation')
    return q

def exact(a,b,end):
    mismatches=[]
    must(0<end<=min(a.num,b.num)and a.spec['case']==b.spec['case'],'timing')
    for k in (*KEYS,'unity','unityNext',*itertools.chain(*GROUPS.values())):
        def values(t):
            x=t(k)[:end]
            if k in ('unity','unityNext','bind'):return x-t('unity')[0]
            if k in ('fixed','fixedNext'):return x-t('fixed')[0]
            return x
        indices=np.flatnonzero(values(a)!=values(b))
        if len(indices):mismatches.append([k,int(indices[0])])
    return mismatches
def equal_reader(a,b,count):
    return [k for k in NATIVE if k!='unity' and not np.array_equal(a[k][:count],b[k][:count])]

def outcome(obs,trace,t,d):
    def first(field):
        which=np.flatnonzero(obs[field][t+1:t+13]>0)
        return int(which[0])+1 if len(which)else None
    path={k:obs[k][t-3:t+13].tolist()for k in NATIVE if k not in ('unity','tick')}
    result=dict(before=int(obs['face'][t]),after=int(obs['face'][t+1]),
         available=int(obs['usable'][t]),already=int(obs['running'][t]),body=bool(np.all(obs['body'][t:t+13])),
         start={k:first(k)for k in ('running','evading','invulnerable')},path=path)
    result['displacement']={k:[d*(float(obs[k][t+j])-float(obs[k][t])) for j in (3,6,12)]for k in ('root','foot')}
    result['change']={k:float(trace(k)[t+11]-trace(k)[t-1])for k in ('hp','damage','taken')}
    return result

def run(name):
    e,f,v,app=registered(name);book=e/'work'/(name+'-receipts')
    must(read(book/'protocol.json')['protocol']==sha(f),'assignment')
    proc=v['versions'][app];prior=v['previous'];cases={};working={}
    for c,r in v['origins'].items():
        anchor=r['reference']
        if prior:
            base=e/'核验'/(prior['tag']+'_turn.json')
            first=read(base)['cases'][c]['rows'][0]
            anchor=first['role']['label']
            must(sha(e/'实验'/anchor/'slot01/dash-window.bin')==first['native'] and
                 sha(e/'实验'/anchor/'slot01/meter-000.f64')==first['meter'],'basis')
        ref=Trace(e/'实验'/anchor/'slot01')
        cases[c]=dict(rows=[],t=r['at'],reference=anchor)
        working[c]=(ref,native(ref) if prior else None,[])
    for job,role in zip(v['jobs'],v['tasks']):
        c=role['case'];k=role['label'];t=role['t']
        path=e/'实验'/k;ticket=book/(k+'.json');r=read(ticket)
        must(r['exit']==0 and len(r['hashes'])==4 and all(sha(path/h)==x for h,x in r['hashes'].items()),'receipt')
        tape=e/'实验'/(name+'_inputs')/(k+'.bin');meta=read(path/'manifest.json')
        ref,base,views=working[c]
        must(sha(tape)==role['sha']==meta['options']['tape']['sha'] and ref.spec['case']==meta['case'] and
             meta['options']['extra']==json.loads(job[job.index('--extra')+1]),'condition')
        stats,ts=inspect_one(path,tape,proc,1,t+13);view,=ts
        must(stats['finished']and view.num==t+13 and not stats['alarms'] and not stats['page_growth'],'resource')
        observed=native(view)
        stop=t-role['lead'] if prior else t+13
        state=exact(ref,view,stop)
        own=equal_reader(base,observed,stop+1)if prior else []
        obs=outcome(observed,view,t,role.get('direction',1))
        checked=not (state or own or stats['lanes'][0]['exceptions']) and obs['body']
        row=dict(role=role,authority=sha(ticket),native=sha(view.slot/'dash-window.bin'),
            meter=sha(view.slot/'meter-000.f64'),stats=stats,equal_before=stop,
            mismatch=state,additional=own,checked=checked,outcome=obs)
        views.append((view,observed))
        cases[c]['rows'].append(row)
        print(k,c,checked,state[:1],own[:1],obs['before'],obs['after'],obs['available'],obs['start']['running'],
              round(obs['displacement']['root'][1],3))
    for c,data in cases.items():
        ref,base,views=working[c];rows=data['rows'];t=data['t']
        valid=all(x['checked']for x in rows)
        if not prior:
            a,b=views
            compare=projection(a[0],b[0]);extra=equal_reader(a[1],b[1],t+13)
            permitted=valid and compare['equivalent'] and not extra and all(
                r['outcome']['available']>0 and r['outcome']['already']==0 and
                r['outcome']['before'] in (-1,1)for r in rows)
            data.update(comparison=compare,extra=extra,pass_calibration=bool(permitted))
            print('BASE',c,permitted)
        else:
            entries={(r['role']['direction'],r['role']['lead'],r['role']['dash']):(r['outcome'],o)
                    for r,o in zip(rows,views)}
            must(len(entries)==16,'factorial')
            contrasts=[]
            for d,h in itertools.product([-1,1],range(4)):
                move,(a,u)=entries[d,h,False];dash,(b,w)=entries[d,h,True]
                engine=exact(a,b,t);reader=equal_reader(u,w,t+1)
                valid=valid and not(engine or reader)
                shifts={k:[x-y for x,y in zip(dash['displacement'][k],move['displacement'][k])]
                        for k in ('root','foot')}
                contrasts.append(dict(direction=d,lead=h,state=engine,extra=reader,net=shifts,
                  facing=dash['before'],available=dash['available'],running=dash['start']['running'],
                  evading=dash['start']['evading'],invulnerable=dash['start']['invulnerable'],
                  signed=dash['displacement']['root'][1],walk=move['displacement']['root'][1]))
            data.update(comparable=bool(valid),contrasts=contrasts)
            print('PAIRS',c,valid)
    record=dict(code=v['code'],assignment=sha(f),program=proc,parent=prior,cases=cases,
      scope='Fixed-engine starts and measured pre-action state only. Each cell is a single execution. A dash and its direction do not establish reduction of future harm.')
    dst=e/'核验'/(name+'_turn.json')
    if dst.exists():must(read(dst)==json.loads(json.dumps(record)),'repeat')
    else:save(dst,record)
if __name__=='__main__':
    if sys.argv[1]=='build':compile_lab(sys.argv[2])
    elif sys.argv[1]=='plan':plan(*sys.argv[2:4],float(sys.argv[4]),*sys.argv[5:])
    else:run(sys.argv[1])
