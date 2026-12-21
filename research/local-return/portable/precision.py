"""Pre-experiment power calculation for paired binary goal outcomes. Standard library.
For planning only. Requires independent initial conditions. If sampling repeatedly
from a single save, cluster first and reconsider whether paired binary power applies.
"""
from math import fsum,lgamma,exp,log,log1p,ceil,sqrt,comb
from functools import lru_cache
from statistics import NormalDist
def mass(n,p):
    if not(0<=p<=1 and n>=0):raise ValueError('binomial inputs')
    if p==0:return [1.0]+[0.]*n
    if p==1:return [0.]*n+[1.]
    mode=min(n,int((n+1)*p))
    a=[0.]*(n+1);a[mode]=1.
    q=p/(1-p)
    for j in range(mode,n):a[j+1]=a[j]*(n-j)/(j+1)*q
    for j in range(mode,0,-1):a[j-1]=a[j]*j/(n-j+1)/q
    z=fsum(a);return [x/z for x in a]
@lru_cache(None)
def critical(discordant,alpha):
    s=0.;k=-1
    for i,v in enumerate(mass(discordant,.5)):
        s+=v
        if 2*s>alpha+1e-14:break
        k=i
    return k
@lru_cache(None)
def conditional(n,q,delta,alpha):
    k=critical(n,alpha)
    if k<0:return 0.
    a=mass(n,min(1.,.5+.5*delta/q))
    return fsum(a[:k+1])+fsum(a[-1-k:])
def power(n,q,delta,alpha=.05):
    if not 0<=delta<=q<=1 or n<1 or not 0<alpha<1:raise ValueError('incompatible discordance or sample size')
    if q==0:return 0.
    return fsum(p*conditional(i,q,delta,alpha)for i,p in enumerate(mass(n,q))if p>1e-15)
def scale(q,delta=.1,alpha=.05,desired=.80,floor=100):
    if not (0<delta<=q<=1 and 0<alpha<1):raise ValueError('power calculation')
    # Conservative critical level for the most stringent step-down comparison.
    z=NormalDist().inv_cdf(1-alpha/2);g=NormalDist().inv_cdf(desired)
    normal=ceil(((z*sqrt(q)+g*sqrt(max(0.,q-delta*delta)))/delta)**2)
    precision=ceil(1.959964**2*q/.10**2)
    lower=max(floor,precision)
    n=max(lower,normal)
    if n>20000:raise ValueError('design too large for exact grid; report approximation separately')
    while power(n,q,delta,alpha)<desired:n+=1
    # Return a sufficient fixed-N recommendation. Discrete tests need not
    # be monotone for all q, so this does not assert global minimality.
    return dict(discordance=q,alpha=alpha,delta=delta,approx=normal,precision=precision,
       planned=n,actual_power=power(n,q,delta,alpha),at100=power(100,q,delta,alpha))
def sanity():
    for d in range(50):
        for a in (.05,.01,.1):
            k=critical(d,a)
            if k>=0:assert (2*sum(comb(d,j)for j in range(k+1)))/(2**d)<=a+1e-12
            assert (2*sum(comb(d,j)for j in range(k+2)))/(2**d)>a-1e-12
    for n in (5,30,100,320):
        assert power(n,.28,0.)<=.05+1e-12
        assert abs(power(n,.45,.45)-sum(mass(n,.45)[6:]))<1e-10
    print('PASS paired power checks')
if __name__=='__main__':
    sanity()
    for q in (.12,.20,.30):
        for a in (.05,.01):
            for d in (.1,.05):print(scale(q,d,a))

