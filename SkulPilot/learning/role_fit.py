"""Compare the performance of teammates, conditioning on the encounter and opening.
Measurements are observational. Cross validation groups all repeated episodes by seed.
"""
from pathlib import Path
import os,sys,collections,math,itertools,json,argparse
os.environ.setdefault('OPENBLAS_NUM_THREADS','1')
os.environ.setdefault('MKL_NUM_THREADS','1')
import numpy as np
from head_windows import paired,dataset
def encode(q):
    scale=max(q['cap'],1)
    price=q['armor']/scale
    damage=math.log1p(q['dealt']/110)
    stress=min(.55,q['taken']/scale)
    change=np.clip(q['delta']/scale,-.4,.15)
    outcome=[min(4.4,damage),stress,change]
    prog=(q['chapter']-3)/2
    grade=(q['tier']-1.5)/1.5
    crowded=min(q['crowd']-1,2)/2
    distance=min(1,q['gap']/5)
    early=q['opening']*1.
    hero=float(q['major']>=2)
    boss=float(q['major']==3)
    exposed=q['life']-.75
    health=math.log1p(max(0,q['maxFoe'])/400)/4
    barrier=min(1,price*6)
    # Common scene variation is a nuisance variable, never a vote for a specific head.
    shared=[4*distance,3*crowded,2*health,hero,boss,3*early,2*exposed,2*barrier,
            q['anticipate'],q['dash'],q['ground'],q['immune'],q['ready'],crowded*hero,
            early*distance,early*hero,crowded*early,distance**2*2,hero*distance,distance*prog]
    ranks=[1.5*grade,grade*hero,.9*grade*early,.8*grade*prog,.7*grade*distance,.75*grade*crowded]
    # Generic effects and confidence-shrunk residuals for observed families only.
    identity=[1.4,grade,hero,.65*boss,.9*prog,1.15*early,distance*1.45,crowded*1.25,.75*barrier,exposed,
             early*hero,.7*early*prog,.8*grade*early,.8*early*distance]
    return shared,ranks,identity,outcome
class Pairs:
    def __init__(self,rows):
        branches=paired(rows)
        self.labels=sorted({r['a'] for r in rows})
        self.nhead=len(self.labels)
        sample=encode(rows[0])
        self.k=len(sample[0]);self.g=len(sample[1]);self.d=len(sample[2]);self.offset=self.k+self.g
        ngroups=len(branches)
        x=np.zeros((ngroups,self.offset+self.nhead*self.d))
        y=np.zeros((ngroups,3))
        sizes=np.zeros((ngroups,2))
        heads=np.zeros((ngroups,2),int)
        seeds=[];tags=[];major=[]
        for j,(aa,bb) in enumerate(branches):
            seeds.append(aa[0]['seed'])
            tags.append(aa[0]['name'])
            major.append(any(r['major']>=2 for r in aa+bb))
            for side,rr in enumerate([aa,bb]):
                head=rr[0]['a']
                index=self.labels.index(head)
                heads[j,side]=index
                start=self.offset+index*self.d
                sizes[j,side]=len(rr)
                shared,tiers,special,v=zip(*(encode(q)for q in rr))
                sign=(-1)**side
                for i,l,blocks in [(0,self.k,shared),(self.k,self.g,tiers),(start,self.d,special)]:
                    x[j,i:i+l]+=sign*np.mean(blocks,axis=0)
                y[j]+=sign*np.mean(v,axis=0)
        self.names=tags;self.x=x;self.y=y;self.seeds=np.asarray(seeds);self.major=np.asarray(major)
        self.sizes=sizes;self.heads=heads
        self.vote=np.minimum(3.8,np.sqrt(2/np.sum(1./sizes,axis=1)))
        self.u=np.asarray([1,-1.35,3.0])
        self.target=y@self.u
    def solve(self,valid=None,lam=22,export=False,robust=True):
        seed=self.seeds
        if valid is None:valid=np.ones(len(seed),dtype=bool)
        train=seed[valid]
        freq=collections.Counter(train)
        weights=self.vote[valid]*np.asarray([1/math.sqrt(max(1,freq[k]/45))for k in train])
        x=self.x[valid].copy();y=self.y[valid]
        support=[]
        index=self.heads[valid]
        for i,h in enumerate(self.labels):
            at=np.any(index==i,axis=1)
            seeds=set(train[at]);n=len(seeds)
            scale=n/(n+2.) if n>1 else 0.
            support.append(dict(head=h,seeds=n,rooms=int(at.sum()),shrink=scale))
            start=self.offset+self.d*i
            x[:,start:start+self.d]*=scale
        coeffs=[]
        for active in ([x.shape[1]] if export else [self.k,self.offset,x.shape[1]]):
            z=x[:,:active]
            w=weights
            diag=np.full(active,lam,dtype=float)
            diag[:self.k]*=.65
            for iteration in range(3 if robust else 1):
                beta=np.linalg.solve(z.T@(w[:,None]*z)+np.diag(diag),z.T@(w[:,None]*y))
                resid=(y-z@beta)@self.u
                w=weights/np.sqrt(1+(resid/.85)**2)
            if active>self.offset:
                for i,item in enumerate(support):
                    start=self.offset+self.d*i
                    beta[start:start+self.d]*=item['shrink']
            coeffs.append(beta)
        return coeffs,support
    def predict(self,method='seed'):
        groups=self.seeds if method=='seed' else self.heads[:,0]+self.nhead*self.heads[:,1]
        estimates=np.zeros((len(groups),4))
        for key in sorted(set(groups)):
            held=groups==key
            # When assessing transfer to a withheld team, exclude its seeds as well.
            if method=='both':
                if int(held.sum())<15:continue
                forbid=self.seeds[held]
                train=~np.isin(self.seeds,forbid)
            else:train=~held
            beta,_=self.solve(train)
            for i,b in enumerate(beta):
                estimates[held,i+1]=self.x[held,:len(b)]@b@self.u
        return estimates
    def eval(self,est,scope=None):
        if scope is None:scope=np.ones(len(self.seeds),bool)
        y=self.target[scope];z=est[scope]
        unique,s=np.unique(self.seeds[scope],return_inverse=True)
        s=s.reshape(-1)
        votes=self.vote[scope]
        balanced=votes/np.bincount(s,weights=votes)[s]
        def avg(x):return np.average(x,axis=0,weights=balanced)
        d=(z-y[:,None])**2
        err=avg(d)
        meaningful=np.abs(y)>.12
        pred=avg(((z*y[:,None])>0)*meaningful[:,None])/avg(meaningful)
        # Seed-block uncertainty for reduction relative to the ranks-and-context model.
        means=np.bincount(s,weights=balanced*(d[:,2]-d[:,3]))
        rng=np.random.default_rng(4271)
        dist=means[rng.integers(0,len(means),(2000,len(means)))].mean(axis=1)
        return dict(n=len(y),groups=len(unique),mse=err.tolist(),mae=avg(np.abs(z-y[:,None])).tolist(),
                    informative=int(meaningful.sum()),sign=pred.tolist(),better=int(sum(means>0)),
                    gain95=np.quantile(dist,[.025,.5,.975]).tolist())
    def export(self,beta,support):
        base=beta[self.k:self.offset]
        segments=beta[self.offset:].reshape(self.nhead,self.d,3)
        values=np.r_[base,segments.reshape(-1,3)]
        return dict(version=1,heads=self.labels,ranks=self.g,effects=self.d,coeff=np.round(values.reshape(-1),7).tolist(),
                    opening=np.round(beta[[5,14,15,16]].reshape(-1),7).tolist(),
                    seedSupport=[v['seeds'] for v in support],roomSupport=[v['rooms'] for v in support])
def summarize(p):
    votes=p.predict()
    held=p.predict('both')
    cross=np.any(held!=0,axis=1)
    beta,support=p.solve(export=True);beta=beta[0]
    slices={'all':np.ones(len(p.y),bool),'major':p.major,'minor':~p.major,'both_observed_at_least_3':(p.sizes.min(axis=1)>=3)}
    cv={k:p.eval(votes,q)for k,q in slices.items()}
    cv['hold_team_and_seed']=p.eval(held,cross)
    cv['hold_team_and_seed_major']=p.eval(held,cross&p.major)
    return p.export(beta,support),dict(seeds=[int(q)for q in np.unique(p.seeds)],rooms=len(p.y),counts=support,observations=int(p.sizes.sum()),
        sources=sorted(set(p.names)),order=['zero','context','context_rank','context_rank_identity'],utility=p.u.tolist(),
        conditions='Within-room head comparisons. A single held seed includes all associated teams and episodes. Transfer tests withhold all seeds containing each held team, and require 15 scenarios.',cv=cv)
def save(source,dest):
    rows=dataset(source)
    p=Pairs(rows)
    model,fit=summarize(p)
    dest.mkdir(exist_ok=True,parents=True)
    for label,output in [('roles',model),('roles_fit',fit)]:
        (dest/(label+'.json')).write_text(json.dumps(output,allow_nan=False,indent=1),encoding='utf8')
    print(fit['rooms'],fit['observations'],flush=True)
    for k,v in fit['cv'].items():
        print(k,v['n'],[round(x,4) for x in v['mse']], [round(x,4) for x in v['sign']],v['better'],'of',v['groups'],np.round(v['gain95'],4),flush=True)
    print('tracked',[(x['head'],x['seeds'])for x in fit['counts']])
if __name__=='__main__':
    pa=argparse.ArgumentParser()
    pa.add_argument('data',type=Path);pa.add_argument('dest',type=Path)
    a=pa.parse_args();save(a.data,a.dest)
