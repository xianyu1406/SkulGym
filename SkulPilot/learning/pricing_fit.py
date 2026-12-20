"""Cross-fitted appraisal of flat item bonuses in historical counterfactual inventories.

Transient item modifiers are not available on the inactive player; predict the
visible stat term using the observed attributes at that point. No item identities
enter the fitted basis and no completion outcomes enter the objective.
"""
import os
os.environ['OPENBLAS_NUM_THREADS']='1';os.environ['MKL_NUM_THREADS']='1';os.environ['OMP_NUM_THREADS']='1'
from pathlib import Path
import sys,json,collections,hashlib,math,argparse
import numpy as np

ATTR=[0,2,3,4,8,9,10,22,25,27,28,44]
def features(ch,slots,context,attrs):
    hp,rev,magic,physical_scale,magic_scale=context
    if physical_scale<=0 or magic_scale<=0:
        physical_scale=magic_scale=1.55+.38*max(0,ch-1)+.055*slots
    p,m=max(.7,physical_scale),max(.7,magic_scale)
    hp=max(100,hp)
    cap=lambda z:min(.65,max(-.65,z))
    # The same log-utility units as live item analysis. The ratios vary by
    # build. Non-multiplicative flat health has its own saturating channel.
    v=np.array([(126 if rev or hp<200 else 94)*cap(attrs[0]/hp),
                98*(1-magic)*cap(attrs[2]/p),98*magic*cap(attrs[3]/m),
                -147*cap(math.log(max(.15,attrs.get(4,1)))),
                10*cap(attrs[8]),52*cap(attrs[9]),17*cap(attrs[10]),28*cap(attrs[22]),
                0,28*cap(attrs[27]),28*cap(attrs[28]),0],dtype='float64')
    # Separate finite evidence for the action type and its actual damage mix.
    priors=v.sum()
    bytype=v.copy()
    bytype[8]=20*cap(attrs[25]);bytype[-1]=10*cap(attrs[44])
    z=np.array([1.,.5-magic,.5-slots/9.,ch/5.-.5,1/p-.4,1/m-.4,rev-.5])
    x=np.r_[np.outer(bytype,z).ravel(),24*attrs[2]*(magic-.5),24*attrs[3]*(magic-.5)]
    return priors,x
def parse(path):
    values=collections.defaultdict(collections.Counter)
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        name,k,label,category,value=line.split('\t')
        index=int(k)
        assert index in ATTR
        assert category==('Percent' if index==4 else 'Constant' if index==0 else 'PercentPoint')
        values[name][index]+=float(value)
    return values
def fit(doc,attrs):
    points=doc['samples'];design=[features(q['chapter'],q['items'],q['inputs'],attrs[q['item']]) for q in points]
    y=np.asarray([q['y']for q in points]);prior=np.array([v for v,x in design])
    x=np.array([q for _,q in design])
    seeds=np.array([q['seed'] for q in points]);names=np.array([q['item']for q in points])
    kept=collections.Counter(names);samples=collections.Counter(seeds)
    def fit_one(mask):
        included=collections.Counter(names[mask]);episodes=collections.Counter(seeds[mask])
        w=np.array([1/math.sqrt(included[i]*episodes[s])for s,i in zip(seeds[mask],names[mask])])
        w/=w.mean()
        X=x[mask];Y=y[mask]-prior[mask]
        beta=np.zeros(X.shape[1])
        for _ in range(4):
            weight=w/np.sqrt(1+((Y-X@beta)/5)**2);W=X.T*weight
            beta=np.linalg.solve(W@X+np.eye(X.shape[1])*450,W@Y)
        return beta
    results={}
    for key,groups in [('unseen_seed',seeds),('unseen_item',names)]:
        cv=np.zeros_like(y);mean=np.zeros_like(y)
        for val in sorted(set(groups)):
            keep=groups!=val;test=~keep;b=fit_one(keep)
            cv[test]=np.clip(prior[test]+x[test]@b,-74,74)
            mean[test]=np.mean(y[keep])
        def measure(values):
            e=values-y
            return dict(mae=float(abs(e).mean()),rmse=float(np.sqrt(np.mean(e**2))),bias=float(np.mean(e)))
        results[key]=dict(count=len(y),folds=len(set(groups)),omitted=measure(y*0),constant=measure(mean),proxy=measure(np.clip(prior,-74,74)),calibrated=measure(cv))
    beta=fit_one(np.ones_like(y,dtype=bool))
    report=dict(inputs=len(y),seeds=sorted(map(int,set(seeds))),items=len(kept),episodes=len({q['episode']for q in points}),tests=results)
    return beta,report
def build(contexts,pool,terms,out):
    doc=json.loads(contexts.read_bytes())
    attrs=parse(terms)
    beta,result=fit(doc,attrs)
    print(result['inputs'],result['items'],len(result['seeds']),result['episodes'])
    for mode,r in result['tests'].items():print(mode,[(k,round(v['mae'],3),round(v['rmse'],3))for k,v in r.items() if isinstance(v,dict)])
    for f in sorted(pool.glob('*.json')):
        if f.stem!='pool' and not f.stem.startswith('part'):continue
        content=json.loads(f.read_bytes())
        code=sorted(attrs);table=[];matched=0;age=[]
        for row in content['builds']:
            x=row.split('\t');ch=int(x[4]);n=len(x)-6
            context=doc['contexts'].get(row)
            if not context:context=[150+10*ch+6*n,0,.5,0,0]
            else:matched+=1
            age.append(int(context[1]))
            for name in code:
                prior,v=features(ch,n,context,attrs[name])
                gain=float(np.clip(prior+v@beta,-74,74))
                table.append(round(gain,4))
        content.update(stat_ids=code,stat_scores=table,spent_revive=age)
        out.mkdir(parents=True,exist_ok=True)
        (out/f.name).write_text(json.dumps(content,ensure_ascii=False,separators=(',',':'),allow_nan=False),encoding='utf8')
        if f.stem=='pool':
            result.update(covered=len(code),matched=matched,contexts=len(content['builds']),source=hashlib.sha256(pool.joinpath('pool.json').read_bytes()).hexdigest())
            a=np.reshape(table,(-1,len(code)))
            for k in ('CloneStamp','HeartOfAscetic','PrincesBox','TheRing','BasicCarleonStaff','VeiledMask'):
                print(k,np.round(np.quantile(a[:,code.index(k)],[.1,.5,.9]),2))
    doc=json.loads((pool/'pool_fit.json').read_bytes());doc['pricing']=result;doc['sha256']=hashlib.sha256((out/'pool.json').read_bytes()).hexdigest()
    (out/'pool_fit.json').write_text(json.dumps(doc,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf8')
    (out/'pricing_fit.json').write_text(json.dumps(dict(info=result,coef=beta.tolist()),indent=1,allow_nan=False),encoding='utf8')
if __name__=='__main__':
    parser=argparse.ArgumentParser()
    for name in ['examples','pool','terms','out']:parser.add_argument(name,type=Path)
    q=parser.parse_args();build(q.examples,q.pool,q.terms,q.out)

