"""Offline matched event review. Standard library only. No training, game or network."""
from review_budget import *
import json,gzip,sys,hashlib,math,random,csv,io
from statistics import mean
from pathlib import Path
def load(p):return json.loads(p.read_bytes())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def event_candidates(trace,lead,look):
    return [[i for i in e['opportunity']if lead<=e['t']-trace['t'][i]<=look]for e in trace['link']]
def sample(case,block,lead,policies):
    t=case['t'];n=len(t);scores=case['scores']
    check(len(set(t))==n and t==sorted(t),'time order')
    check(all(len(x)==n for x in scores.values()),'availability')
    candidates=event_candidates(case,lead,9)
    check(len({e['t']for e in case['link']})==len(candidates),'repeated event')
    cap=limits(n,block,candidates)
    def evaluate(alarms):
        check(len({v//block for v in alarms})==len(alarms)and all(0<=v<n for v in alarms),'budget')
        pairs=match(candidates,alarms)
        check(len(pairs)<=cap['maximum'],'excess credit')
        return dict(count=len(alarms),covered=len(pairs),terminal=sum(case['link'][e]['end']for k,e in pairs),
           lead=sum(case['link'][e]['t']-t[k]for k,e in pairs),witness=[[t[k],case['link'][e]['t']]for k,e in pairs])
    results={}
    for name,values in scores.items():
        cut=Cut(**policies[name][str(block)])
        picked=online(values,block,cut)
        results[name]=evaluate(picked)
        results['top_'+name]=evaluate(hindsight(values,block))
    phases=[evaluate(list(range(j,n,block)))for j in range(block)]
    results['periodic']={k:mean(z[k]for z in phases)for k in ('count','covered','terminal','lead')}
    return dict(key=case['key'],n=n,limits=cap,outputs=results)
def combined(rows):
    output={};q=rows[0]
    bounds={k:sum(r['limits'][k]for r in rows)for k in q['limits']}
    for name in q['outputs']:
        items=[z['outputs'][name]for z in rows]
        entry={k:sum(v[k]for v in items)for k in ('count','covered','lead','terminal')}
        entry['units']=sum(v['covered']>0 for v in items)
        entry['per_alarm']=entry['covered']/entry['count']if entry['count']else None
        entry['avg_lead']=entry['lead']/entry['covered']if entry['covered']else None
        output[name]=entry
    def paired(a,b):
        delta=[x['outputs'][a]['covered']-x['outputs'][b]['covered']for x in rows]
        rng=random.Random(90717)
        boot=sorted(sum(rng.choices(delta,k=len(delta)))/len(delta)for i in range(10000))
        return dict(n=len(delta),different=sum(d!=0 for d in delta),higher=sum(d>0 for d in delta),lower=sum(d<0 for d in delta),
            estimate=mean(delta),interval=[boot[249],boot[9749]]if min(delta)!=max(delta)else None,
            present=sum(d for x,d in zip(rows,delta)if x['key']=='s007'),without_trigger=mean(d for x,d in zip(rows,delta)if x['key']!='s007'))
    comparisons={a+'-'+b:paired(a,b)for a,b in [('original','geometry'),('uniform','original'),('opportunity','original'),('original','periodic')]}
    return dict(limits=bounds,online=output,comparisons=comparisons)
def run(d):
    tests()
    cfg=load(d/'review_budget.json');spec=load(d/'阈值.json');raw=d/'候选窗口.json.gz'
    check(sha(raw)==load(d/'成本.json')['measures']and spec['source']==sha(d/'review_budget.json'),'identity')
    data=json.loads(gzip.decompress(raw.read_bytes()))
    check(len(data)==24 and sum(len(q['link'])for q in data)==117 and sum(len(q['t'])for q in data)==30038,'scope')
    summary={};proof=[];table=[]
    for b in [cfg['budget'],*cfg['other_budgets']]:
        for low in [cfg['minimum_lead'],1]:
            rows=[sample(x,b,low,spec['scores'])for x in data]
            overview=combined(rows)
            summary[f'{b}/{low}']=overview
            for x in rows:
                proof.append(dict(block=b,lead=low,**x))
                for name,item in x['outputs'].items():
                    table.append(dict(block=b,lead=low,case=x['key'],rule=name,slots=x['n'],maximum=x['limits']['maximum'],
                        alarms=item['count'],events=item['covered'],total_lead=item['lead']))
            print('PASS',b,low,overview['limits'],{k:z['covered']for k,z in overview['online'].items()if not k.startswith('top_')})
    stream=io.StringIO(newline='');csv0=csv.DictWriter(stream,fieldnames=list(table[0]));csv0.writeheader();csv0.writerows(table)
    for name,body in [('告警核对.csv',stream.getvalue().encode('utf-8-sig')),
             ('性能与界限.json',(json.dumps(summary,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=1)+'\n').encode('utf8')),
             ('一对一归属.json',(json.dumps(proof,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=1)+'\n').encode('utf8'))]:
        path=d/name
        if not path.exists():path.write_bytes(body)
        check(path.read_bytes()==body,'reconstruction '+name)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('please do not disable tests')
    run(Path(__file__).resolve().parent)
