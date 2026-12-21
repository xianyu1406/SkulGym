"""A score threshold for limited-horizon, independent draws from an empirical law.
The streaming interface cannot access future observations or the realized outcome.
A block is a fixed number of eligible inputs, not a gameplay duration.
"""
from itertools import accumulate,product
from math import isclose,isfinite,fsum
from bisect import bisect_right
from fractions import Fraction as F

def thresholds(values,budget):
    if type(budget)is not int or budget<1:raise ValueError('positive block length')
    s=sorted(values)
    if not s or any(not isfinite(v)or not 0<=v<=1 for v in s):raise ValueError('scores must lie in [0,1]')
    suffix=list(accumulate(reversed(s),initial=0.0))
    table=[0.]
    for _ in range(budget):
        k=bisect_right(s,table[-1])
        v=(k*table[-1]+suffix[len(s)-k])/len(s)
        # Clamp only round-off at distribution or monotonicity boundaries.
        table.append(min(float(s[-1]),max(table[-1],v)))
    return tuple(table)

class Remaining:
    """At most one alert per block. Accept ties. A partial block can go unused."""
    def __init__(self,values):
        q=tuple(values)
        if len(q)<2 or q[0]!=0 or not all(isfinite(v)and 0<=v<=1 for v in q) or any(a>b for a,b in zip(q,q[1:])):
            raise ValueError('invalid threshold schedule')
        self.level=q;self.n=len(q)-1;self.left=self.n;self.used=False
    def add(self,score):
        if not isfinite(score)or not 0<=score<=1:raise ValueError('invalid score')
        accept=bool(not self.used and score>=self.level[self.left-1])
        self.used=self.used or accept
        self.left-=1
        if not self.left:self.used=False;self.left=self.n
        return accept

def stream(scores,values):
    policy=Remaining(values)
    return [i for i,s in enumerate(scores)if policy.add(s)]
def tests():
    # For small known discrete distributions enumerate all paths and compare to
    # a separate direct expression for the expected value of the chosen observation.
    for s in [(F(0),F(1,2),F(1)),(F(1,10),F(1,10),F(9,10)),(F(0),),(F(1,2),)]:
        x=thresholds([float(a)for a in s],6)
        v=F(0)
        for n in range(1,7):
            v=sum(max(z,v)for z in s)/len(s)
            paths=list(product(s,repeat=n))
            value=F(0)
            for path in paths:
                observed=[float(v0)for v0 in path]
                ids=stream(observed,x[:n+1])
                assert len(ids)==1
                value+=path[ids[0]]
                assert all(stream(observed[:k],x[:n+1])==[a for a in ids if a<k]for k in range(n))
            assert isclose(float(v),x[n],abs_tol=1e-12) and value/len(paths)==v
    for sequence in [(0.,.8,.4),(1.,.2),(0.,float('nan'))]:
        try:Remaining(sequence)
        except ValueError:continue
        raise AssertionError('invalid gate')
    print('PASS 24 finite-horizon distributions, enumerated decisions, partial blocks and prefix causality')
if __name__=='__main__':tests()
