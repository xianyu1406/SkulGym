"""Controlled action redirects on abstract, unit-cost support graphs.

Only graph topology is measured. All disturbances and all outcomes in this
module are synthetic and must be kept out of episode or win-rate statistics.
"""
from __future__ import annotations
from collections import defaultdict,deque
from dataclasses import dataclass,asdict
from pathlib import Path
from statistics import mean
import math,random,json,csv,hashlib,argparse

INF=math.inf
CONDITIONS=('clear','once','persistent','p25','p75')
POLICIES=('nominal','avoid','expected','known')

def digest(path):
    with path.open("rb")as f:return hashlib.file_digest(f,"sha256").hexdigest()
def dist(reverse,goal,removed=None):
    costs=[INF]*len(reverse);costs[goal]=0
    queue=deque([goal])
    while queue:
        v=queue.popleft()
        for u in reverse[v]:
            if costs[u]!=INF or (u,v)==removed:continue
            costs[u]=1+costs[v];queue.append(u)
    return costs

@dataclass(frozen=True)
class Redirect:
    s:int;g:int;v:int;w:int;d:int
    after:int;back:int
    bypass:int|float;escape:int|float

def enumerate_cases(edges,backward=False):
    rev=[[]for _ in edges]
    for u,ends in enumerate(edges):
        for v in ends:rev[v].append(u)
    pair_total=0;out=[]
    for goal in range(len(edges)):
        cost=dist(rev,goal);succ=[]
        for u,ends in enumerate(edges):
            best=[q for q in ends if cost[q]+1==cost[u]and cost[q]<INF]
            succ.append((max if backward else min)(best) if best else None)
        for u,ends in enumerate(edges):
            v=succ[u]
            if v is None:continue
            pair_total+=1
            if len(ends)<2:continue
            without=dist(rev,goal,(u,v))
            for w in ends:
                if w==v or cost[w]==INF or cost[w]<=cost[u]:continue
                x=w
                while cost[x]>cost[u]:x=succ[x]
                if x!=u:continue
                assert without[v]==cost[v]
                out.append(Redirect(u,goal,v,w,cost[u],without[v],cost[w]-cost[u],without[u],without[w]))
    return pair_total,out

def estimates(q,p):
    if not 0<=p<=1:raise ValueError('probability')
    a=1+(1-p)*q.after
    one=a+p*q.escape if p>0 else a
    retry=(a+p*q.back)/(1-p) if p<1 else INF
    return min(q.bypass,one,retry)

def scenario(q,policy,condition,history,budget):
    # The only uncertain action is s->v. Every other action follows
    # a known deterministic shortest segment. Stop at the exact budget.
    spent=0;attempt=0;location='start'
    def finish(cost):
        return int(spent+cost) if spent+cost<=budget else budget+1
    while spent<budget:
        if policy=='avoid'and attempt:
            hop=q.bypass if location=='start'else q.escape
            if hop<INF:return finish(hop)
        if policy in ('expected','known'):
            if policy=='known':
                p={'clear':0.0,'persistent':1.0,'p25':.25,'p75':.75}[condition]
            else:
                p=(attempt+1)/(attempt+2) if attempt else 0.0
            value=estimates(q,p)
            if location=='away' and q.escape<INF and q.escape<=q.back+value:return finish(q.escape)
            if q.bypass<INF and q.bypass<=value and p>0 and location=='start':return finish(q.bypass)
        if location=='away':
            spent+=q.back;location='start';continue
        if attempt>=len(history):raise ValueError("short disturbance tape")
        spent+=1;fail=history[attempt];attempt+=1
        if not fail:return finish(q.after)
        location='away'
    return budget+1

def disturbances(condition,budget,seed):
    if condition=='clear':return [[False]*budget]
    if condition=='once':return [[True]+[False]*(budget-1)]
    if condition=='persistent':return [[True]*budget]
    probability={'p25':.25,'p75':.75}[condition]
    out=[]
    for i in range(16):
        rng=random.Random(seed+'#'+str(i))
        out.append([rng.random()<probability for j in range(budget)])
    return out

def evaluate(layout,backward):
    edges=layout['edges']
    if len(edges)<1 or any(not isinstance(x,int)or x<0 or x>=len(edges)for s in edges for x in s):
        raise ValueError("invalid graph")
    total,cases=enumerate_cases(edges,backward)
    groups=defaultdict(list)
    for c in cases:groups[(c.s,c.g)].append(c)
    info=dict(layout=layout['key'],origin=layout['origin'],reachable=total,eligible=len(groups),
              cases=len(cases),escape=sum(c.escape<INF for c in cases),fallback=sum(c.escape==INF for c in cases))
    buckets=defaultdict(list);detail=[]
    for (s,g),specs in groups.items():
        pair=defaultdict(list)
        for q in specs:
            basis=layout['key']+'/'+','.join(map(str,(q.s,q.g,q.v,q.w)))
            large=3*q.d+12
            case={k:v if v!=INF else None for k,v in asdict(q).items()}
            for condition in CONDITIONS:
                masks=disturbances(condition,large,basis)
                for mode,budget in [('main',2*q.d+6),('extra',large)]:
                    seq={}
                    for policy in POLICIES:
                        if condition=='once' and policy=='known':continue
                        steps=[scenario(q,policy,condition,t,budget)for t in masks]
                        hit=sum(x<=budget for x in steps)
                        hits=hit/len(steps);cost=sum(steps)/len(steps)
                        observed=(sum(t for t in steps if t<=budget)/len(steps))
                        seq[policy]=[hit,sum(steps)]
                        pair[mode,condition,policy].append([hits,cost,observed])
                    detail.append([case,condition,mode,len(masks),seq])
        for bucket,v in pair.items():
            buckets[bucket].append([sum(a)/len(v)for a in zip(*v)])
    stats={}
    for k,v in buckets.items():
        stats['/'.join(k)]=[sum(a)/len(v)for a in zip(*v)]
    return dict(info=info,means=stats),detail

def aggregate(data):
    out={}
    for source in sorted(set(u['info']['origin']for u in data)):
        group=[x for x in data if x['info']['origin']==source];complete=[x for x in group if x['means']]
        counts={k:sum(v['info'][k]for v in group) for k in ('reachable','eligible','cases','escape','fallback')}
        labels=set(k for x in complete for k in x['means'])
        results={}
        for label in sorted(labels):
            prob,cost,win_cost=[mean(x['means'][label][j]for x in complete)for j in range(3)]
            results[label]=dict(reach=prob,penalized=cost,if_reached=win_cost/prob if prob>0 else None)
        out[source]=dict(**counts,layouts=len(group),usable=len(complete),summary=results)
    return out
def extract(root,folder):
    from terrain_split import fingerprint
    unique={};sources={}
    for name in ('sensor27a','sensor27b','mpc27a','global27a','global27b2','depart27a','price27a','normref27r'):
        file=root/name/'play-0001/graph.tsv';points=folder/(name+'.contacts.json')
        spec=json.loads(points.read_bytes())
        assert digest(file)==spec['files']['graph.tsv']and spec['tag']==name
        sources[name]=dict(graph=digest(file),starts=digest(points))
        active={(x["room"],x["version"])for x in spec["contacts"]}
        support=defaultdict(dict);arcs=defaultdict(set)
        with file.open(encoding="utf-8-sig")as stream:
            for row in csv.DictReader(stream,delimiter="\t"):
                k=int(row['room']),int(row['version'])
                if k not in active:continue
                i=int(row['id'])
                if row['kind']=='ground':
                    support[k][i]=tuple(float(row[f])for f in ('left','right','y'))+(int(row['flags']),)
                else:arcs[k].add((i,int(row['target'])))
        for k in sorted(support):
            decks=support[k];code=fingerprint(decks.values())
            if code in unique:continue
            assert sorted(decks)==list(range(len(decks)))
            edges=[sorted(v for i,v in arcs[k]if i==u and v!=u)for u in range(len(decks))]
            unique[code]=dict(key=code,origin='diagnostic'if name=='normref27r'else'development',
                       example=[name,*k],edges=edges)
    return dict(measured_sources=sources,layouts=list(unique.values()))

def run(bundle,directory):
    import gzip,time
    start=time.perf_counter();cpu=time.process_time()
    cohort=json.loads(bundle.read_bytes())
    maps=cohort['layouts'];assert len(set(g['key']for g in maps))==len(maps)
    directory.mkdir(exist_ok=False)
    results=dict(study="synthetic step costs on observed topology",method=digest(Path(__file__)),
        inputs=digest(bundle),summary={},cases={})
    for name,reverse in [('forward',False),('backward',True)]:
        reports=[];path=directory/(name+'.jsonl.gz')
        with gzip.GzipFile(filename=str(path),mode='xb',mtime=0)as file:
            for g in maps:
                obs,records=evaluate(g,reverse);reports.append(obs)
                for record in records:
                    file.write((json.dumps([g["key"],*record],allow_nan=False,separators=(',',':'))+'\n').encode())
        results['summary'][name]=aggregate(reports)
        results['cases'][name]=dict(receipts=digest(path),layouts=reports)
    results.update(elapsed=time.perf_counter()-start,cpu=time.process_time()-cpu)
    with (directory/'outcome.json').open('x',encoding='utf8')as f:
        json.dump(results,f,sort_keys=True,allow_nan=False,indent=1)
    for group,v in results['summary']['forward'].items():
        print(group,{k:z for k,z in v.items()if k!='summary'})
        for condition in CONDITIONS:
            print(condition,[(p,round(z['reach'],3),round(z['penalized'],2)) for p in POLICIES
                  if (z:=v['summary'].get("main/"+condition+"/"+p))is not None])
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    tasks=p.add_subparsers(dest='op',required=True)
    x=tasks.add_parser('extract')
    x.add_argument('root',type=Path);x.add_argument('folder',type=Path);x.add_argument('output',type=Path)
    y=tasks.add_parser('run')
    y.add_argument('input',type=Path);y.add_argument('directory',type=Path)
    a=p.parse_args()
    if a.op=='extract':
        obj=extract(a.root,a.folder)
        with a.output.open('x',encoding='utf8')as f:json.dump(obj,f,allow_nan=False,sort_keys=True,indent=1)
        print('layouts',len(obj['layouts']))
    else:run(a.input,a.directory)
