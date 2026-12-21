"""Common-outcome evaluation of paired training eligibility changes.
Reads only a completed training artifact and validation matrix, never deployment labels.
"""
import os
for s in ('OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','MKL_NUM_THREADS'):os.environ[s]='1'
from pathlib import Path
from collections import Counter,defaultdict
from statistics import mean
import numpy as np
import json,math,csv,time,sys,hashlib,io,platform
from paired_axes import summarize
from learning import unpack,forward
from censored_score import contrast
load=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def check(ok,msg):
    if not ok:raise ValueError(msg)
arms='APB'
focus=['unused','called','all','legacy']
def model_bank(d):
    cfg=load(d/'risk_selection.json')
    trained=load(d/'paired01/trained.json')
    check(sha(d/'risk_selection.json')==trained['registered'],'plan')
    check(sha(d/'risk_selection.py')==trained['program']and cfg['kernel']==sha(d/'learning.py'),'training code')
    check(sha(d/'original.json')==cfg['source'],'initial forecast')
    check(len(trained['fits'])==36 and len(cfg['draws'])==12,'sample size')
    bank={};baseline=None
    for seed in cfg['draws']:
        folder=d/'paired01'/str(seed);sub={}
        pos=load(folder/'positions.json')
        check(len(pos)==41 and sum(z['moved']for z in pos)==cfg['counts']['changed'],'slots')
        for arm in arms:
            file=folder/arm/'uniform.json';row=load(folder/arm/'record.json')
            check(row in trained['fits']and row['seed']==seed and row['arm']==arm and row['steps']==1404 and row['n']==cfg['counts']['n'],'conditions')
            check(row['positions']==sha(folder/'positions.json')and row['parameters']==sha(file),'weight hash')
            sub[arm]=row;bank[seed,arm]=unpack(file)
        baseline=baseline or sub['A']['selection']
        check(baseline==sub['A']['selection']and sub['A']['positive']==sub['P']['positive'],'controls')
        check(len({v['selection']for v in sub.values()})==3,'ineffective treatment')
    return cfg,trained,bank
def losses(p,y):
    v=p.astype('f8')
    truth=y.astype('f8')
    check(len(v)>0 and np.isin(y,[0,1]).all(),'case domain')
    return dict(nll=float(-np.log(np.clip(np.where(truth>0,v,1-v),1e-7,1)).mean()),
        brier=float(np.mean((v-truth)**2)),prediction=float(v.mean()),actual=float(truth.mean()))
def score(d):
    cfg,trained,bank=model_bank(d)
    val=d/'validation';proof=load(val/'投影.json')
    check(sha(val/'投影.json')==cfg['selection']and len(proof['cases'])==24,'fixed validation')
    inputs=list(proof['cases']);seeds=cfg['draws']
    check(len({q['case']for q in inputs})==24 and len({q['source']for q in inputs})==24,'validation appears twice')
    check(set(q['source']for q in inputs).isdisjoint({q['source']for q in load(d/'manifest.json')['samples']}),'overlapping source')
    shapes=(len(seeds),len(inputs));maps={};uncertain={};per=[];rows=defaultdict(Counter);max_err=0.
    moments={};reference=unpack(d/'original.json')
    for col,q in enumerate(inputs):
        case=q['case'];path=val/'inputs'/(case+'.npz')
        check(path.resolve().is_relative_to(val)and sha(path)==q['inputs'],'feature projection')
        with np.load(path,allow_pickle=False)as f:
            x=f['x'];called=f['called'];legacy=f['common'];truth=f['known'];observed=f['runtime']
        check(((truth>=0)|(~legacy)).all()and not np.any(legacy&~called),'legacy support')
        golden=forward(x,reference)[0][:,1]
        err=float(np.max(abs(golden[called]-observed[called])));max_err=max(max_err,err);check(err<.00002,'runtime parity')
        pred={k:forward(x,w)[0][:,1]for k,w in bank.items()}
        for name,condition in [('legacy',legacy),('called',called),('unused',~called),('all',np.ones_like(called))]:
            m=condition&(truth>=0)
            check(m.any(),'all 24 units should contribute')
            base=losses(golden[m],truth[m])
            rows[name].update(dict(available=int(condition.sum()),known=int(m.sum()),y=int((truth[m]==1).sum())))
            for a,seed in enumerate(seeds):
                term={}
                for arm in arms:
                    p=pred[seed,arm]
                    values=losses(p[m],truth[m]);term[arm]=values
                    for metric in ('nll','brier','prediction'):
                        for code,value in [(arm,values[metric]),('original',base[metric])]:
                            key=(name,metric,code)
                            if key not in moments:moments[key]=np.full(shapes,np.nan)
                            moments[key][a,col]=value
                    per.append(dict(seed=seed,case=case,group=name,arm=arm,n=int(m.sum()),**values))
                for metric in ('nll','brier'):
                    b=contrast(pred[seed,'A'][condition],pred[seed,'B'][condition],truth[condition],metric)
                    check(abs(b['observed']-term['B'][metric]+term['A'][metric])<1e-10,'paired scores')
                    uncertain.setdefault((name,metric),[]).append([b['min_difference'],b['max_difference']])
    result={}
    for name in focus:
        result[name]=dict(available=dict(rows[name]))
        for k in ('nll','brier','prediction'):
            outcomes={v:moments[name,k,v]for v in [*arms,'original']}
            check(all(np.isfinite(q).all()for q in outcomes.values()),'matrix mask')
            detail=dict(mean={label:float(table.mean())for label,table in outcomes.items()})
            if k!='prediction':
                detail['differences']={a+'-'+b:summarize(outcomes[a]-outcomes[b],draws=10000,seed=381719)
                    for a,b in [('B','A'),('P','A'),('B','P'),('B','original'),('A','original')]}
                detail['missing_bounds']=np.mean(uncertain[name,k],axis=0).tolist()
            result[name][k]=detail
    # Compare changes between the two query domains for the same draw and episode.
    a=moments['unused','nll','B']-moments['unused','nll','A']
    b=moments['called','nll','B']-moments['called','nll','A']
    contrast_domains=summarize(a-b,draws=10000,seed=381719)
    coeff={arm:mean([q['positive']/q['n']for q in trained['fits']if q['arm']==arm])for arm in arms}
    return dict(original_identity=sha(d/'paired01/trained.json'),comparison=result,domain_difference=contrast_domains,
            order=seeds,positive_fraction=coeff,parity=max_err),per
def same(a,b):
    if type(a)is float:return math.isclose(a,b,abs_tol=1e-9,rel_tol=1e-5)
    if isinstance(a,dict):return a.keys()==b.keys()and all(same(v,b[k])for k,v in a.items())
    if isinstance(a,list):return len(a)==len(b)and all(same(l,r)for l,r in zip(a,b))
    return a==b
def test():
    z=summarize(np.zeros((12,24)));check(z['delta']==0 and z['p']==1 and z['crossed_ci']==[0.,0.],'zero')
    q=np.tile(np.linspace(-1,1,12),(24,1)).T;a=summarize(q)
    check(a['training_ci'][1]>a['training_ci'][0]and abs(a['conditional_ci'][1]-a['conditional_ci'][0])<1e-14,'draw only')
    q=np.tile(np.linspace(-1,1,24),(12,1));a=summarize(q)
    check(a['conditional_ci'][1]>a['conditional_ci'][0]and abs(a['training_ci'][1]-a['training_ci'][0])<1e-14,'world only')
    print('PASS variation axes and tied effect')
def run(d):
    test();t=time.perf_counter();a=time.process_time()
    result,table=score(d)
    p=d/'配对估计.json'
    if not p.exists():p.write_text(json.dumps(result,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=1)+'\n',encoding='utf8',newline='\n')
    check(same(load(p),result),'contrast output')
    csv0=d/'逐模型损失.csv'
    if not csv0.exists():
        with csv0.open('x',encoding='utf-8-sig',newline='')as f:
            out=csv.DictWriter(f,fieldnames=list(table[0]));out.writeheader();out.writerows(table)
    with csv0.open(encoding='utf-8-sig',newline='')as f:
        saved=list(csv.DictReader(f));check(len(saved)==len(table),'cell count')
        for orig,z in zip(table,saved):
            for k,value in orig.items():check(same(value,float(z[k]))if type(value)is float else str(value)==z[k],'per cell '+k)
    if not(d/'复核成本.json').exists():
        (d/'复核成本.json').write_text(json.dumps(dict(wall=time.perf_counter()-t,cpu=time.process_time()-a,reader=sha(Path(__file__))),indent=2),encoding='utf8')
    for name,x in result['comparison'].items():
        q=x['nll']['differences']['B-A']
        print(name,x['available'],round(q['delta'],8),q['crossed_ci'],q['beneficial'],round(q['p'],6),flush=True)
    print('PASS',len(table),'training-episode-region records, paired inference and row-matched placement')
if __name__=='__main__':run(Path(__file__).resolve().parent)
