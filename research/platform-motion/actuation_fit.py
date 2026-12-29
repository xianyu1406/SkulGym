"""Prospective Bernoulli availability from generic state categories.

The score for an attempted command must be captured before observing the next
control. A condition without examples shrinks to its parent, never to a veto.
"""
from __future__ import annotations

import math
from collections import defaultdict
from statistics import fmean


class Rates:
    def __init__(self):
        self.sums=defaultdict(lambda:[0,0])

    def get(self,group,prior):
        wins,total=self.sums.get(group,(0,0))
        return (wins+2.*prior)/(total+2.)

    @staticmethod
    def keys(x):
        # These are opaque equality keys. No game-specific identity or action
        # name is matched by the learner.
        return ((),(0,x["blocked"]),(1,x["state"]),(2,x["blocked"],x["state"]))

    def consume(self,x,target):
        if target not in (0,1):
            raise ValueError("binary target")
        for k in self.keys(x):
            v=self.sums[k]
            v[0]+=int(target);v[1]+=1

    def predict(self,x):
        root,physical,motion,both=self.keys(x)
        p=self.get(root,.5)
        q=self.get(physical,p)
        return dict(always=1.,hard=float(not x["blocked"]),rate=p,blocked=q,mode=self.get(motion,p),joint=self.get(both,q))

    def export(self):
        return [[list(k),a,b]for k,(a,b)in self.sums.items()]


def measures(pairs):
    if not pairs:return dict(n=0)
    eps=1.e-6
    brier=[];loss=[];hits=denied=misses=saved=0
    for p,y in pairs:
        if not 0<=p<=1 or y not in (0,1):raise ValueError("invalid probability or label")
        brier.append((p-y)**2)
        loss.append(-math.log(max(eps,min(1-eps,p if y else 1-p))))
        if p>=.5:
            if y:hits+=1
            else:misses+=1
        elif y:denied+=1
        else:saved+=1
    return dict(n=len(pairs),brier=fmean(brier),logloss=fmean(loss),kept_success=hits,
                rejected_success=denied,kept_failure=misses,rejected_failure=saved)


def materialize(x):
    """Numeric covariates available before the response is observed."""
    return [float(x[k])for k in ("blocked","phase","ground","prior_jump","moving","moving_change",
            "guard","invulnerable","available","ceiling","wall","horizontal","vertical",
            "request_down","remaining","known_ground","thin","dt")]


def logistic_fit(points,reg=2.):
    import numpy as np
    modes=sorted(set(row["state"]for row,y in points))
    a=np.array([materialize(row)+[float(row["state"]==m)for m in modes]for row,y in points],dtype=float)
    y=np.asarray([int(y)for row,y in points],dtype=float)
    if not (0<sum(y)<len(y))or reg<=0 or not np.isfinite(a).all():
        raise ValueError("not a finite training set with both outcomes")
    center=a.mean(axis=0);sd=a.std(axis=0)
    valid=sd>1.e-8
    sd[~valid]=1
    X=np.column_stack((np.ones(len(y)),np.clip((a[:,valid]-center[valid])/sd[valid],-6.,6.)))
    b=np.zeros(X.shape[1]);b[0]=math.log((y.sum()+1)/(len(y)-y.sum()+1))
    alpha=np.full(len(b),reg);alpha[0]=0.
    def cost(z):
        t=X@z
        return (np.logaddexp(0.,t)-t*y).sum()+.5*((z*z)*alpha).sum()
    for step in range(80):
        p=1./(1+np.exp(-np.clip(X@b,-60.,60.)))
        g=X.T@(p-y)+alpha*b
        matrix=(X.T*(p*(1-p)))@X+np.diag(alpha)
        direction=np.linalg.solve(matrix,g)
        t=1.
        while cost(b-direction*t)>cost(b)+1.e-10 and t>1.e-8:t*=.5
        b-=direction*t
        if np.max(abs(direction*t))<1.e-8:break
    else:raise RuntimeError("not converged")
    return dict(modes=modes,offset=center.tolist(),scale=sd.tolist(),active=valid.tolist(),weight=b.tolist(),
        iter=step+1,reg=reg,training=len(points),positives=int(y.sum()),objective=float(cost(b)))


def logistic_score(model,x):
    a=materialize(x)+[float(x["state"]==m)for m in model["modes"]]
    adjusted=[max(-6.,min(6.,(v-m)/s))for v,m,s,k in zip(a,model["offset"],model["scale"],model["active"],strict=True)if k]
    value=model["weight"][0]+sum(w*t for w,t in zip(model["weight"][1:],adjusted,strict=True))
    return 1./(1+math.exp(-max(-60,min(60,value))))


def fit(rows):
    bank=Rates()
    pairs=[(r["x"],r["y"])for r in rows]
    for x,y in pairs:bank.consume(x,y)
    return bank,logistic_fit(pairs)


def aggregate(results):
    if not results:return {}
    return {name:measures([(r["scores"][name],r["y"])for r in results])for name in results[0]["scores"]}


def casewise(train,test):
    overlap={r["case"]for r in train}&{r["case"]for r in test}
    if overlap or len({r["case"]for r in test})!=1:
        raise ValueError("overlap or invalid validation block")
    fitted,weights=fit(train)
    online=Rates();prior=-1;predictions=[]
    for item in test:
        if item["t"]<=prior:raise ValueError("online order")
        x=item["x"]
        scores=fitted.predict(x)
        scores["logistic"]=logistic_score(weights,x)
        scores.update({"online_"+k:v for k,v in online.predict(x).items()if k in ("rate","blocked","mode","joint")})
        predictions.append(dict(case=item["case"],t=item["t"],y=item["y"],scores=scores))
        # Only the *next-control* outcome is used. Subsequence and landing
        # labels are not available for this update.
        online.consume(x,item["y"])
        prior=item["t"]
    return dict(scores=aggregate(predictions),weights=weights,probabilities=fitted.export(),
          training=sorted({r["case"]for r in train}),validation=test[0]["case"],rows=predictions)


def cross_validate(groups):
    if len(groups)<2 or any(not g for g in groups):raise ValueError("distinct saves required")
    splits=[]
    for i,fold in enumerate(groups):
        train=[q for j,part in enumerate(groups)if i!=j for q in part]
        splits.append(casewise(train,fold))
    all_scores=aggregate([r for f in splits for r in f["rows"]])
    for key,model in all_scores.items():
        model.update(mean_case_brier=fmean(d["scores"][key]["brier"]for d in splits),
                     mean_case_logloss=fmean(d["scores"][key]["logloss"]for d in splits))
    return dict(folds=splits,models=all_scores)
