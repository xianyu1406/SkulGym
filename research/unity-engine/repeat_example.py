"""Anonymous held-key intervals. Sequence order and key identities are not required."""
from pathlib import Path
from collections import Counter
import json
from repeat_contract import HeldClock,uniform_clock

def compare(samples):
    c=Counter()
    for item in samples:
        x,other,first,n,events=item
        if (type(n)is not int or n<40 or n>10000 or
            not all(type(i)is int and 0<=i<n for i in events)or sorted(set(events))!=events):raise ValueError('repeat observations')
        c.update(intervals=1,held=n,events=len(events))
        for label,origin,kind,accept in [('local',x,'last',True),('alternate',other,'last',True),
                                        ('early_rounding',x,'each',True),('strict',x,'last',False)]:
            clock=HeldClock(keys=1,first=.8,interval=.1,precision='binary32',inclusive=accept)
            for i in range(n):
                now=uniform_clock(origin,first+i,60,kind)
                v=clock.step(now,int(i>0),1,int(i in events))
                c[label]+=v.discrepancy
                if label=='local':c['equal']+=v.equal
    return dict(c)
def main():
    p=Path(__file__).resolve().parent/'data/hold-intervals.json';s=json.loads(p.read_bytes())
    if not s['intervals']:raise ValueError('no data')
    result=compare(s['intervals'])
    if result!=s['expected']:raise ValueError('independent hold check failed')
    return result
if __name__=='__main__':print(json.dumps(main(),sort_keys=True))
