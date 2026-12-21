"""Causal alarm policy plus a separate retrospective scoring and matching layer.
No labels, future scores or horizon length enter the streaming selector.
A review slot is not an issued protective action.
"""
from dataclasses import dataclass
from fractions import Fraction as F
from math import isfinite
from collections import defaultdict
def check(q,msg):
    if not q:raise ValueError(msg)
@dataclass(frozen=True)
class Cut:
    limit:float
    tied_n:int
    tied_d:int
    def __post_init__(self):
        check(isfinite(self.limit)and type(self.tied_n)is int and type(self.tied_d)is int and 0<=self.tied_n<=self.tied_d and self.tied_d>=1,'invalid cutoff')
def calibration(values,block):
    """Top ceil(n/block) mass. No downstream label is accepted."""
    check(type(block)is int and block>0,'block')
    v=sorted(values,reverse=True)
    check(v and all(isfinite(x)for x in v),'scores')
    top=(len(v)+block-1)//block
    level=v[top-1];tied=sum(q==level for q in v)
    quota=top-sum(q>level for q in v)
    return Cut(float(level),quota,tied)
class Selector:
    def __init__(self,block,cut):
        check(type(block)is int and block>0 and isinstance(cut,Cut),'selector arguments')
        self.block=block;self.cut=cut;self.phase=0;self.used=False;self.carry=cut.tied_d
    def add(self,x):
        """Advance once for each eligible observation. Reset per independent episode."""
        check(isfinite(x),'nonfinite rating')
        tie=False
        if x==self.cut.limit:
            self.carry+=2*self.cut.tied_n
            if self.carry>=2*self.cut.tied_d:
                tie=True;self.carry-=2*self.cut.tied_d
        forced=self.phase==self.block-1
        flagged=not self.used and (x>self.cut.limit or tie or forced)
        self.used=self.used or flagged
        self.phase+=1
        if self.phase==self.block:self.phase=0;self.used=False
        return bool(flagged)
def online(values,block,cut):
    rule=Selector(block,cut)
    return [i for i,z in enumerate(values)if rule.add(z)]
def hindsight(values,block):
    """Diagnostic only. This needs the complete future block, including its length."""
    check(type(block)is int and block>0 and all(isfinite(x)for x in values),'bad batch')
    return [max(range(j,min(j+block,len(values))),key=lambda m:values[m])for j in range(0,len(values),block)]
def match(eligible,chosen):
    """Maximal number of one-to-one event credits under the recorded eligibility links."""
    active=set(chosen);check(len(active)==len(chosen),'duplicate review slot')
    links={};visit={}
    def augment(event,loop):
        for key in eligible[event]:
            if key not in active or visit.get(key)==loop:continue
            visit[key]=loop
            if key not in links or augment(links[key],loop):
                links[key]=event
                return True
        return False
    possible=[i for i,x in enumerate(eligible)if x]
    for k in sorted(possible,key=lambda m:(len(eligible[m]),m)):augment(k,k)
    check(len(set(links.values()))==len(links),'duplicate credit')
    return sorted((a,i)for a,i in links.items())
def limits(n,block,eligible):
    check(n>=0 and type(block)is int and block>0 and all(0<=v<n for q in eligible for v in q),'index')
    reduced=[sorted({x//block for x in q})for q in eligible]
    capacity=(n+block-1)//block
    return dict(hits=len(eligible),available=sum(bool(x)for x in eligible),blocks=capacity,
            maximum=len(match(reduced,list(range(capacity)))))
def tests():
    from itertools import product,combinations
    for n in (0,1,2,11,12,13,18):
        sample=[.0,.1,.9,.0,.8,.0]*4
        scores=sample[:n];cut=calibration(sample,4)
        chosen=online(scores,4,cut)
        assert len({j//4 for j in chosen})==len(chosen)and len(chosen)in(n//4,(n+3)//4)
        assert online(sample,4,cut)[:len(chosen)]==chosen
    # Each reported match is a genuine edge and no event is counted twice.
    # Compare to direct assignment for all 512 graphs of three events by three slots.
    for flags in product((0,1),repeat=9):
        graph=[[j for j in range(3)if flags[3*i+j]]for i in range(3)]
        result=match(graph,[0,1,2])
        best=0
        for seq in product(*[[-1,*v]for v in graph]):
            take=[v for v in seq if v>=0]
            if len(take)==len(set(take)):best=max(best,len(take))
        assert len(result)==best and all(x in graph[i]for x,i in result)
    assert limits(4,2,[[0,1],[1],[2,3]])['maximum']==2
    assert len(online([1.]*110,10,calibration([1.]*100,10)))==11
    assert online([0.]*7,10,Cut(.3,1,1))==[]
    try:calibration([],2)
    except ValueError:pass
    else:raise AssertionError('no thresholds')
    print('PASS prefix invariance, incomplete blocks, tie mass and 512 matching graphs')
if __name__=='__main__':tests()
