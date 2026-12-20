"""Estimate combat utility from completed development encounters only.

Partial pooling of skull families, item rarity, inscription activation, cross-effects and
essences. Challenge variables and between-room position are nuisance controls only.
Estimates are predictive associations, not randomized treatment effects.
"""
import math,json,collections,argparse,sys,os,re
from pathlib import Path
import numpy as np
GRADE={'Common':0,'Rare':1,'Unique':2,'Legendary':3}
def context(r):
    count=max(1,r['enemies'])
    threat=math.log1p(r['threat'])/9
    ch=r['chapter'];era=r['room']/16
    return [1.,float(r['mode']==10),float(ch>=2),float(ch>=3),float(ch>=4),float(ch>=5),
            float(r['kind']=='elite'),float(r['kind']=='boss'),float(r['stage']>0),era,
            min(3,count/12.),min(r['max_group']/6.,3),threat,threat*threat,math.log1p(r['threat']/count)/6,
            1-r['start']/max(r['cap'],1),float(r['at_revive']>0),r['gear_count']/8,
            int(r['mode']==10)*int(r['kind']!='normal'),r['mode']/10*era,math.log1p(count),int(r['chapter']==1 and r['room']<6)]
def feature(r):
    x=collections.Counter()
    teams=sorted([r['skull'],r['partner']])
    fam=[(n,GRADE.get(g,0)) for n,g in ((r['skull'],r['tier']),(r['partner'],r['backup'])) if n]
    for head,rank in fam:
        x['skull/'+head]+=1
        x['grade']+=rank*.45
        if rank>=2:x['rare/'+head]+=1
    if teams[0]:x['team/'+'+'.join(teams)]=1
    for slot in r['inventory'] or []:
        if not slot:continue
        name,one,two,g=slot.split('|')
        x['item/'+name]+=1
        x['quality']+=GRADE.get(g,0)*.32
    active=[]
    for row in r['inscriptions'] or []:
        name,num,bonus,steps,ticks=row.split('|')
        if int(steps)>0:
            x['effect/'+name]=float(steps)
            active.append(name)
    x['active']=len(active)*.42
    for i,k in enumerate(sorted(active)):
        for p in sorted(active)[:i]:x['pair/'+p+'+'+k]=.42
        for a,_ in fam:x['affinity/'+a+'+'+k]=.58
    if r['essence']:
        x['essence/'+r['essence']]=1
        x['charged']=1
    for p in (r['powers'] or []):
        k,z=p.split('/')
        x['ability/'+k]=math.sqrt(int(z))
    return dict(x)
def signals(r):
    # Net health movement, including revival cost, and observed sustained output.
    cap=max(100,r['cap']);duration=r['duration']
    incoming=max(0,r['incoming'])/cap
    revived=int(r['life_lost'])
    net=(r['loss']-r['recovery'])/cap+revived*.77
    hp=-np.clip(.80*net+.20*incoming,-.45,1.9)
    dps=math.log(12+min(r['dps'],1600))
    return dps,hp
def dataset(folder,exclude):
    rows=[]
    for p in sorted(folder.glob('*.json')):
        if p.stem in exclude:continue
        for r in json.loads(p.read_text(encoding='utf8')):
            if r['duration']<4 or r['end']=='stalled' or not r.get('inventory') or r['threat']<25 or r['dps']<2:continue
            rows.append(r)
    return rows
def make(rows):
    fac=[feature(r) for r in rows]
    keys=sorted(set(k for f in fac for k in f))
    context_rows=np.array([context(r) for r in rows],dtype=float)
    builds=np.array([[f.get(k,0.) for k in keys] for f in fac],dtype=float)
    y=np.array([signals(r) for r in rows])
    groups=np.array([r['seed'] for r in rows])
    return keys,context_rows,builds,y,groups
def fit(keys,base,builds,y,g,reg=24):
    z=collections.Counter(g)
    w=np.array([math.sqrt(1/z[k]) for k in g]);w/=w.mean()
    groups=np.unique(g)
    n=np.count_nonzero(builds,axis=0)
    seen=np.array([np.any(builds[g==k]!=0,axis=0) for k in groups]).sum(axis=0)
    ok=(seen>=2)&(n>=5)
    x=np.c_[base,builds[:,ok]]
    # Larger penalty for build attributes with scant cross-seed evidence.
    lam=np.r_[.0001,np.full(base.shape[1]-1,.58),reg*(1+2/seen[ok])]
    model=np.zeros((base.shape[1]+len(keys),2))
    for i in range(3):
        beta=np.linalg.solve(x.T@(x*w[:,None])+np.diag(lam),x.T@(y*w[:,None]))
        resid=y-x@beta
        wr=1/np.maximum(1,np.sqrt((resid[:,0]/.85)**2+(resid[:,1]/.65)**2))
        w=np.array([math.sqrt(1/z[k]) for k in g])*wr;w/=w.mean()
    model[:base.shape[1]]=beta[:base.shape[1]]
    model[base.shape[1]:][ok]=beta[base.shape[1]:]
    return model,n,seen
def forecasts(keys,base,builds,y,groups):
    ob=[]
    for g in sorted(set(groups)):
        train=(groups!=g);valid=~train
        if sum(train)<36:continue
        theta,_,_=fit(keys,base[train],builds[train],y[train],groups[train])
        b0,_,_=fit([],base[train],np.zeros((int(train.sum()),0)),y[train],groups[train])
        p0=base[valid]@b0;p1=np.c_[base,builds][valid]@theta
        ob.append((int(g),y[valid],p0,p1))
    return ob
def reliability(folds):
    # Shrink each predictive head separately if its cross-seed residuals add little.
    cross=np.zeros(2);scale=np.ones(2)*.025
    for g,y,p0,p1 in folds:
        delta=p1-p0
        cross+=np.mean(delta*(y-p0),axis=0)
        scale+=np.mean(delta**2,axis=0)
    return np.clip(cross/scale,0.,1.)
def cv(keys,base,builds,y,groups):
    outs=[]
    obs=forecasts(keys,base,builds,y,groups)
    for g,x,p0,p1 in obs:
        mask=groups!=g
        # Estimate shrinkage only from other seeds, including in calibration.
        a=reliability(forecasts(keys,base[mask],builds[mask],y[mask],groups[mask]))
        p2=p0+a*(p1-p0)
        err=lambda yhat:np.mean((yhat-x)**2,axis=0).tolist()
        outs.append(dict(seed=g,n=len(x),base=err(p0),raw=err(p1),model=err(p2),scale=a.tolist()))
    def avg(k):return np.average(np.array([q[k] for q in outs]),axis=0,weights=np.array([q['n'] for q in outs])).tolist()
    def close(k):return np.mean([q[k] for q in outs],axis=0).tolist()
    return dict(out_of_seed=outs,reference=avg('base'),unscaled=avg('raw'),enhanced=avg('model'),
                equal_weight_base=close('base'),equal_weight=close('model'),scale=reliability(obs).tolist())
def main():
    p=argparse.ArgumentParser();p.add_argument('data',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--exclude',nargs='*',default=[])
    a=p.parse_args()
    rows=dataset(a.data,a.exclude)
    keys,base,x,y,g=make(rows)
    val=cv(keys,base,x,y,g)
    model,n,seen=fit(keys,base,x,y,g)
    coefs=model[base.shape[1]:]*np.asarray(val["scale"])
    factors=sorted([(k,float(a),float(b),int(c),int(d)) for k,(a,b),c,d in zip(keys,coefs,n,seen) if a or b])
    info=dict(**val,n=len(rows),seeds=sorted(int(e) for e in set(g)),source={r['name']:r['trace'] for r in rows},
              features=[dict(term=k,output=u,health=v,contexts=c,seeds=d) for k,u,v,c,d in factors])
    data=dict(version=1,keys=[r[0] for r in factors],outgoing=[r[1] for r in factors],health=[r[2] for r in factors])
    a.out.mkdir(exist_ok=True,parents=True)
    for name,obj in [('loadout',data),('loadout_fit',info)]:
        (a.out/(name+'.json')).write_text(json.dumps(obj,indent=1,ensure_ascii=False,allow_nan=False),encoding='utf8')
    print(len(rows),len(set(g)),len(factors),val['reference'],val['enhanced'])
    for k,u,v,c,d in sorted(factors,key=lambda q:-abs(q[1]*.5+q[2]))[:18]:print(k,round(u,3),round(v,3),c,d)
if __name__=='__main__':main()
