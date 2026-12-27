"""Portable timing summaries. Only use an observed transfer, never an imputed one.

The same extraction model can describe a deterministic or stochastic engine.
No game API, scheduler, clock alteration or replay of control inputs is here.
"""
from pathlib import Path
from statistics import median
import json
import hashlib
import csv
import sys

def check(ok,why):
    if not ok:raise ValueError(why)
def read(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def save(p,value):
    with p.open('x',encoding='utf8',newline='\n')as f:
        f.write(json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False,separators=(',',':'))+'\n')

def extract(root,keys):
    trials=[];files={};stream=None;seen=set();cohorts=[];methods={}
    for key in keys:
        check(key.replace('_','').isalnum(),'identifier')
        f=root/'核验'/(key+'.json');v=read(f)
        check(v['technical']and v['role']in ('interval','components','mapwait'),'validated timing batch')
        files[key]=sha(f)
        tag=key[:-(len(v['role'])+1)]
        study=root/'work'/(tag+'.json');q=read(study)
        check(v['source']==sha(study)and q['tag']==tag and q['methods']==v['code'],'sealed recipe')
        check(q['program']==v['program']==methods.setdefault(v['role'],v['program']),'program')
        s=q['parameters']['stream'];stream=stream or s
        check(s==stream and sha(root/'实验'/(tag+'_sequence/buttons.bin'))==s,'input')
        labels=[]
        for target,run in zip(q['allocation'],v['rows'],strict=True):
            x=run['data'];y=run['measurement'];c=x['crossings'];code=run['label']
            check(code not in seen and y['passed']and code==target['label']and target['frames']==y['frames']
                  and target['variant']==run['arm'] and target['case']==run['case']=='castle','row')
            seen.add(code);labels.append(code)
            folder=root/'实验'/code/'slot01'
            check(all(sha(folder/p)==d for p,d in x['hashes'].items())and
                sha(folder/'actions.bin')==stream,'capture')
            windows=[]
            for a,b in zip(x['original']['spans'],x['used']['spans'],strict=True):
                check(all(b[k]==a[k]for k in ('kind','first','last','frames','paused')),'matching spans')
                windows.append(dict(kind=a['kind'],begin=a['first'],end=a['last']+1,complete=a['complete'],paused=a['paused'],
                    elapsed=a['prior_s'],native=a['observed'],delivered=b['observed']))
            trials.append(dict(id=code,role=v['role'],stage=v['stage'],condition=run['arm'],
              frames=y['frames'],seconds=x['seconds'],world_seconds=x['game'],whole=y['inclusive'],
              cpu=y['cpu'],private=run['resources']['peak_private'],windows=windows,
              crossing=c[0] if c else None,fixed=x['physics'],paused=x['used']['paused'],replaced=x['changed'],
              count=x['used']['covered'],internal_gaps=x['boundary_gaps'],max_gap=x['gaps_ms'][-1]))
        matrix=[]
        for r in v['summary']['comparisons']:
            if v['role']=='interval':a,b,rng,end,core=r['left'],r['right'],r['random'],r['endpoint_differences'],r['core']
            else:a,b,rng,end,core=r['a'],r['b'],r['rng'],r['outcome'],r['states']
            check(not core['groups']['input']['changes'],'actual input changed')
            matrix.append(dict(a=a,b=b,projection=core['common_prefix'],position=core['groups']['world']['first'],
                  clock=core['groups']['clock']['first'],random=rng['pre']['first'],outcomes=end))
        cohorts.append(dict(source=key,labels=labels,comparisons=matrix))
    return dict(schema=1,files=files,programs=methods,inputs=stream,trials=trials,panels=cohorts)

def intervals(row):
    window=row['windows'];n=row['frames'];arrival=row['crossing']
    check(n>0 and row['fixed']>=0 and 0<=row['paused']<=n and 0<row['seconds']<=row['whole'] and
       row['world_seconds']>=0 and row['private']>0 and row['cpu']>0 and not row['internal_gaps'],'bounds')
    if arrival is not None:
        check(0<=arrival['tick']<n and 0<arrival['seconds']<=row['seconds']and
             0<=arrival['physics']<=row['fixed'],'crossing')
    for p in window:
        check(0<=p['kind']<8 and 0<=p['begin']<p['end']<=n and
              0<=p['paused']<=p['end']-p['begin']and p['native']>=0 and p['delivered']>=0,'clock span')
    # The first out/in pair, if observed. End indices are exclusive.
    x=min((p for p in window if p['kind']==1),key=lambda p:p['begin'],default=None)
    y=min((p for p in window if x and p['kind']==0 and p['begin']>=x['end']),key=lambda p:p['begin'],default=None)
    values=dict(lead=x['begin'] if x else None,fade_out=x['end']-x['begin'] if x else None,
        gap=y['begin']-x['end'] if x and y else None,fade_in=y['end']-y['begin'] if y else None,
        remainder=arrival['tick']+1-y['end'] if y and arrival else None)
    if all(z is not None for z in values.values()):
        check(sum(values.values())==arrival['tick']+1,'first crossing')
    values.update(arrival=arrival['tick']if arrival else None,wall=arrival['seconds']if arrival else None,
        physical_hz=row['fixed']/row['seconds'],control_hz=n/row['seconds'],inclusive_hz=n/row['whole'],
        scaled_hz=row['world_seconds']/row['seconds'],physical=row['fixed'],paused=row['paused'],
        duration=row['seconds'],total=row['whole'],cost=row['cpu']*10000/n,peak=row['private'])
    return values

def compute(payload):
    check(payload['schema']==1 and len(payload['inputs'])==64,'format')
    rows=payload['trials'];labels=[v['id']for v in rows]
    check(len(labels)==len(set(labels)) and len({t['frames']for t in rows})==1,'samples')
    panels=[v for p in payload['panels']for v in p['labels']]
    check(panels==labels,'same order')
    scores={r['id']:intervals(r) for r in rows};batches={}
    for role in sorted({v['role']for v in rows}):
        same=[r for r in rows if r['role']==role]
        for r in same:
            group=role+'/'+r['stage']+'/'+r['condition']
            batches.setdefault(group,[]).append(r['id'])
    stats={}
    for k,group in batches.items():
        h=[scores[t]for t in group]
        check(len(h)>=1,'group')
        stats[k]=dict(samples=len(h),medians={field:median([v[field]for v in h])
            if all(v[field]is not None for v in h)else None for field in h[0]})
    comparisons=[];known={}
    for panel in payload['panels']:
        for x in panel['comparisons']:
            check(x['a']in scores and x['b']in scores and x['a']!=x['b'],'pair')
            key=tuple(sorted((x['a'],x['b'])))
            if key in known:
                check(x==known[key],'conflicting repeated comparison')
                continue
            known[key]=x
            comparisons.append(x)
    return dict(metrics=scores,groups=stats,pairs=comparisons)
def save_table(payload,result,target):
    columns=list(next(iter(result['metrics'].values())))
    with target.open('x',encoding='utf-8',newline='')as out:
        stream=csv.writer(out,lineterminator='\n')
        stream.writerow(['id','role','stage','condition','frames',*columns])
        for t in payload['trials']:
            stream.writerow([t[k]for k in ('id','role','stage','condition','frames')]+
                [result['metrics'][t['id']][k]for k in columns])
if __name__=='__main__':
    if sys.argv[1]=='extract':
        d=extract(Path(sys.argv[2]),sys.argv[4:]);compute(d);save(Path(sys.argv[3]),d)
    elif sys.argv[1]=='recompute':
        x=read(Path(sys.argv[2]));dest=Path(sys.argv[3]);y=compute(x);dest.mkdir()
        save(dest/'summary.json',y);save_table(x,y,dest/'timing.csv')
        print('VERIFIED',len(y['metrics']),sha(dest/'summary.json'))
    else:raise SystemExit('extract | recompute')
