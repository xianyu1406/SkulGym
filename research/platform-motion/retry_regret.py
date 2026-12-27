"""Paired, post-hoc robustness analysis on fixed support-graph counterfactuals."""
from pathlib import Path
from collections import defaultdict
import argparse,json,gzip,math,hashlib
from redirect_costs import Redirect,INF,CONDITIONS,disturbances,scenario,digest
def tradeoff(q,budget):
    remaining=budget-1
    if not math.isfinite(q.escape):return None
    cap=lambda x:min(remaining+1,x)
    detour=cap(q.escape)
    if_once=cap(q.back+q.d)
    if_always=cap(q.back+1+q.escape)
    b=max(0,detour-if_once);c=max(0,if_always-detour)
    return b,c

def probability(b,c):
    if min(b,c)<0:raise ValueError("regret cannot be negative")
    return b/(b+c) if b+c else 0.0
def cases(q,condition,budget,tape):
    observed=scenario(q,'avoid',condition,tape,budget)
    if not tape[0] or not math.isfinite(q.escape):return observed,observed
    # One command deviated. Return to the original support and try once.
    if budget<2:return observed,budget+1
    cost=(1+q.back+q.d if not tape[1] else 1+q.back+1+q.escape)
    return observed,min(cost,budget+1)
def policies(q,budget):
    r=tradeoff(q,budget)
    b,c=(0,0) if r is None else r
    return dict(avoid=0,retry=1,discrete=int(b>c),mixture=probability(b,c))
def avg(items):
    return [sum(u)/len(u)for u in zip(*items)]
def parse(raw):
    return Redirect(**{k:(v if v is not None else INF) for k,v in raw.items()})

def metrics(graphs,source,order):
    inputs={row['key']:row['origin']for row in graphs['layouts']}
    direct=source/(order+'.jsonl.gz')
    snapshot=json.loads((source/'outcome.json').read_bytes())
    assert digest(direct)==snapshot['cases'][order]['receipts']
    buckets=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    coverage=defaultdict(lambda:defaultdict(int))
    rows=0
    with gzip.open(direct,'rt',encoding='utf8')as file:
        for line in file:
            code,data,condition,mode,n,logged=json.loads(line)
            q=parse(data);rows+=1
            budget=2*q.d+6 if mode=='main'else 3*q.d+12
            key=code+'/'+','.join(map(str,(q.s,q.g,q.v,q.w)))
            masks=disturbances(condition,3*q.d+12,key)
            assert len(masks)==n
            observed=[cases(q,condition,budget,t)for t in masks]
            base,again=zip(*observed)
            assert [sum(v<=budget for v in base),sum(base)]==logged['avoid']
            total=tradeoff(q,budget)
            if condition=='once':
                tag=inputs[code]+'/'+mode
                coverage[tag]['all']+=1
                if total is None:coverage[tag]['no_escape']+=1
                else:
                    b,c=total
                    coverage[tag]['eligible']+=1
                    coverage[tag]['interior']+=int(b>0 and c>0)
                    coverage[tag]['retry_chosen']+=int(b>c)
            for policy,weight in policies(q,budget).items():
                score=avg([[(1-weight)*x+weight*y,(1-weight)*int(x<=budget)+weight*int(y<=budget)]for x,y in observed])
                for group in ('all','escape')if total is not None else ('all',):
                    index='/'.join([inputs[code],mode,group,condition,policy])
                    buckets[index][code][q.s,q.g].append(score)
                if total is not None and condition=='once':
                    b,c=total
                    index='/'.join([inputs[code],mode,'escape','regret',policy])
                    buckets[index][code][q.s,q.g].append([max((1-weight)*b,weight*c)])
    out={}
    for i,layouts in buckets.items():
        estimate=avg([avg([avg(x)for x in pairs.values()])for pairs in layouts.values()])
        out[i]=dict(layouts=len(layouts),mean=estimate)
    # Reject accidental changes to the paired original weights.
    for name,value in out.items():
        g,m,f,c,k=name.split('/')
        if k=='avoid'and f=='all':
            v=snapshot['summary'][order][g]['summary'][m+'/'+c+'/avoid']
            assert abs(v['penalized']-value['mean'][0])<1e-9 and abs(v['reach']-value['mean'][1])<1e-9
    return dict(rows=rows,coverage=coverage,output=out,source=digest(direct))

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('graphs',type=Path);p.add_argument('source',type=Path);p.add_argument('out',type=Path)
    a=p.parse_args()
    info=json.loads((a.source/'outcome.json').read_bytes())
    assert info['inputs']==digest(a.graphs) and info['method']==digest(Path(__file__).with_name('redirect_costs.py'))
    graphs=json.loads(a.graphs.read_bytes())
    result={k:metrics(graphs,a.source,k)for k in ('forward','backward')}
    result['scope']='Synthetic redirects with exact matched tapes. Mixtures are expectations, not executed game actions.'
    result['method']=digest(Path(__file__))
    with a.out.open('x',encoding='utf8')as f:json.dump(result,f,sort_keys=True,allow_nan=False,indent=1)
    print(result['forward']['coverage'])
    for k in ('regret','once','persistent','p25','p75'):
        print(k,[[round(n,4) for n in result['forward']['output']['development/main/escape/'+k+'/'+mode]['mean']]
               for mode in ('avoid','retry','discrete','mixture')])
