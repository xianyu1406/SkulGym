"""Evaluate fixed scores on different observable origins. No policy is changed."""
from censored_score import contrast,across_episodes,require,tests,np
from collections import defaultdict,Counter
from statistics import mean
import json,gzip,hashlib,sys,io,csv
from pathlib import Path
read=lambda p:json.loads(p.read_bytes())
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def score_model(s,x):
    require(s['dimensions']==[64,48,24,4],'dimensions')
    for j,n in enumerate(s['dimensions'][1:]):
        x=x@np.asarray(s['w%d'%j],dtype='<f4').reshape(n,-1).T+np.asarray(s['b%d'%j],dtype='<f4')
        if j<2:x=np.maximum(0,x)
    return 1/(1+np.exp(-np.clip(x[:,1],-27,27)))
def run(d):
    proof=read(d/'投影.json');formal=read(d/'observability_protocol.json');stats=read(d/'统计.json')['validation']['all']
    require(sha(d/'observability_protocol.json')==proof['protocol']and sha(d/'统计.json')==formal['prior'],'binding')
    params={}
    for k,signature in proof['weights'].items():
        f=d/(k+'.json');require(sha(f)==signature,'model')
        params[k]=read(f)
    reports=defaultdict(lambda:defaultdict(lambda:defaultdict(list)))
    omitted=[];obs=[];totals=defaultdict(Counter);nmax=0.;under=[]
    for q in proof['cases']:
        case=q['case'];source=d/'inputs'/(case+'.npz')
        require(sha(source)==q['inputs']and source.resolve().is_relative_to(d),'observations')
        with np.load(source,allow_pickle=False)as z:
            x=z['x'];called=z['called'];old=z['common'];strict=z['strict'];known=z['known'];ready=z['ready'];t=z['t']
            runtime=z['runtime']
        require(np.array_equal(called,runtime>=0)and not (old&~called).any()and len(x)==len(called)==len(t)and np.isfinite(x).all(),'eligibility')
        p={k:score_model(m,x)for k,m in params.items()};r=p['original'];error=float(abs(r[called]-runtime[called]).max())
        require(error<.00002,'changed runtime score')
        nmax=max(nmax,error)
        require(len(x)==q['observed']+q['opportunities']and int(called.sum())==q['observed'],'coverage')
        selections={'common':(called,np.where(old,known,-1)),'specific':(called,strict),'observed':(called,known),
                     'unused':(~called,known),'unused_ready':(~called&ready,known),'all':(np.ones_like(called),known)}
        for key,(valid,target)in selections.items():
            y=target[valid]
            for alt in ('uniform','opportunity'):
                for loss in ('nll','brier'):
                    reports[key][alt][loss].append(contrast(r[valid],p[alt][valid],y,loss))
            verified=valid&(target>=0)
            if not verified.any():continue
            score=r[verified].astype('f8');truth=target[verified]
            hits=truth>0;alerts=score>=float(np.float32(.085))
            z=dict(windows=int(valid.sum()),observed=int(verified.sum()),pos=int(hits.sum()),high=int(alerts.sum()),joint=int((hits&alerts).sum()),
                 average=float(score.mean()),rate=float(truth.mean()),brier=float(((score-truth)**2).mean()),
                 nll=float(-np.log(np.clip(np.where(hits,score,1-score),1e-7,1)).mean()))
            obs.append(dict(case=case,key=key,**z))
            totals[key].update(z)
        for event in q['omissions']:
            k=event['indices']
            require(all(0<event['at']-t[v]<=9 and known[v]==1 and not called[v]for v in k),'candidate exposure')
            active=[i for i in k if ready[i]]
            record=dict(case=case,tick=event['at'],harm=event['original'],fatal=event['terminal'],number=len(k),ready=len(active))
            for name,values in p.items():
                record[name]=max([float(values[i])for i in k],default=None)
                record[name+'_ready']=max([float(values[i])for i in active],default=None)
            omitted.append(record)
    require(len(omitted)==117 and len(proof['cases'])==len({q['case']for q in proof['cases']})==24,'validation counts')
    outcomes={k:{name:{score:across_episodes(values)for score,values in v.items()}for name,v in s.items()}for k,s in reports.items()}
    for state,section in [('common','common'),('specific','specific'),('observed','dense_sampled')]:
        seen=outcomes[state]['uniform']['nll']
        reference=stats['slices'][section]
        require(seen['known']==reference['n']and seen['positive']==reference['positive'],'previous coverage')
    data={}
    for k in totals:
        vv=[q for q in obs if q['key']==k]
        config={label:totals[k][label]for label in ('windows','observed','pos','high','joint')}
        config['n_units']=len(vv)
        for label in ('average','rate','brier','nll'):config[label]=mean(q[label]for q in vv)
        data[k]=config
    cards={}
    for category,key in [('no_visible_input',lambda x:x['number']==0),('eligible_but_not_ready',lambda x:x['number']>0 and x['ready']==0),
          ('ready_below_marker',lambda x:x['ready']>0 and x['original_ready']<float(np.float32(.085))),
          ('ready_above_marker',lambda x:x['ready']>0 and x['original_ready']>=float(np.float32(.085)))]:
        events=[q for q in omitted if key(q)]
        cards[category]=dict(n=len(events),fatal=sum(q['fatal']for q in events),amount=sum(q['harm']for q in events),cases=len({q['case'] for q in events}))
    require(sum(r['n']for r in cards.values())==117 and sum(r['fatal']for r in cards.values())==1,'coverage conservation')
    result=dict(predictions=outcomes,regions=data,missed=cards,max_error=nmax,rows=proof['windows'],additional=proof['additional'])
    return result,omitted,obs
def main(d):
    tests()
    result,missed,obs=run(d)
    for key,rows in [('未评分时点.csv',missed),('起点得分.csv',obs)]:
        stream=io.StringIO(newline='');t=csv.DictWriter(stream,fieldnames=list(rows[0]));t.writeheader();t.writerows(rows)
        p=d/key;b=stream.getvalue().encode('utf-8-sig')
        if not p.exists():p.write_bytes(b)
        require(p.read_bytes()==b,'table changed')
    file=d/'评分边界.json'
    if not file.exists():file.write_text(json.dumps(result,ensure_ascii=False,sort_keys=True,allow_nan=False,indent=1)+'\n',encoding='utf8',newline='\n')
    old=read(file)
    def similar(x,y):
        if type(x)is float:return bool(np.isclose(x,y,atol=1e-8,rtol=1e-5))
        if type(x)is dict:return x.keys()==y.keys()and all(similar(x[k],y[k])for k in x)
        if type(x)is list:return len(x)==len(y)and all(similar(i,j)for i,j in zip(x,y))
        return x==y
    require(similar(old,result),'changed statistics')
    print('PASS',result['rows'],result['additional'],result['max_error'],result['missed'])
    for key,c in result['predictions'].items():
        q=c['uniform']['nll']
        print(key,q['known'],q['positive'],q['estimate'],q['label_interval'])
if __name__=='__main__':main(Path(__file__).resolve().parent)
