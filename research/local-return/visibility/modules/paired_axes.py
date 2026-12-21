"""Paired training draws by shared evaluation units. Extracted from the original two-factor analysis."""
import numpy as np, math
def check(x,t):
    if not x:raise ValueError(t)
def sign_test(d):
    nonzero=int((d!=0).sum());better=int((d<0).sum())
    small=min(better,nonzero-better)
    return dict(beneficial=better,ties=len(d)-nonzero,
        p=min(1,2*sum(math.comb(nonzero,k)for k in range(small+1))/2**nonzero))
def summarize(x,draws=10000,seed=381719):
    x=np.asarray(x,dtype='f8')
    check(x.ndim==2 and min(x.shape)>=2 and np.isfinite(x).all(),'crossed observations')
    R,N=x.shape;rng=np.random.default_rng(seed)
    def counts(n):
        vals=rng.integers(0,n,size=(draws,n))
        return np.column_stack([(vals==i).sum(1)/n for i in range(n)])
    def ci(v):
        v=np.sort(v)
        return [float(v[max(math.ceil(draws*q)-1,0)])for q in (.025,.975)]
    w=counts(R);v=counts(N)
    run=x.mean(1);case=x.mean(0)
    return dict(delta=float(x.mean()),training_ci=ci(w@run),conditional_ci=ci(v@case),
          crossed_ci=ci(((w@x)*v).sum(1)),train_sd=float(run.std(ddof=1)),case_sd=float(case.std(ddof=1)),
          training=run.tolist(),cases=case.tolist(),positive_cases=int((case<0).sum()),**sign_test(run))
