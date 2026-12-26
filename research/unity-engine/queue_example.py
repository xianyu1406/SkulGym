"""Decompose effective work per elapsed second without imputing a missing job.
Only the parallel schedule is compared. Interpretation requires comparable scenarios.
"""
from __future__ import annotations
from pathlib import Path
from statistics import geometric_mean
from collections import Counter,defaultdict
import math,json
from cohort_contract import Segment,combine

KEYS=('fraction','lane_hz','concurrency','usable_hz')
def break_down(segments,*,wall,clients):
    x=list(segments);data=combine(x,inclusive=wall,dispatch=wall,expected_width=clients)
    busy=sum(v.stop-v.start for v in x)
    if not math.isclose(busy,sum(i*t for i,t in enumerate(data['occupancy']))):raise ValueError('overlap')
    if busy<=0 or data['controls']<=0:raise ValueError('empty work')
    value=dict(controls=data['controls'],usable=data['usable'],fraction=data['usable']/data['controls'],
        lane_hz=data['controls']/busy,concurrency=busy/wall,usable_hz=data['usable']/wall,
        fraction_of_capacity=busy/(clients*wall),stops=sum(s.terminal=='death'for s in x),
        elapsed=wall,client_seconds=busy)
    if not math.isclose(math.prod(value[k]for k in KEYS[:-1]),value['usable_hz'],rel_tol=1e-12):raise ValueError('conservation')
    return value

def ratio(reference,candidate):
    if not reference or len(reference)!=len(candidate):raise ValueError('paired groups')
    def mean(items,key):
        values=[x[key]for x in items]
        if not all(math.isfinite(t)and t>=0 for t in values):raise ValueError('non-negative')
        return 0. if min(values)==0 else geometric_mean(values)
    result={}
    for k in KEYS:
        base=mean(reference,k)
        result[k]=mean(candidate,k)/base if base else None
    if all(result[k]is not None for k in KEYS):
        if not math.isclose(math.prod(result[k]for k in KEYS[:-1]),result['usable_hz'],rel_tol=1e-11):
            raise ValueError('cohort factor mismatch')
    return result

def study(records,allow_unequal=False):
    if not records:raise ValueError('empty cohort')
    data=defaultdict(list);overall=Counter();shape=None
    for row in records:
        condition=row['condition']
        if not isinstance(condition,str)or not condition:raise ValueError('condition')
        jobs=[Segment(*t)for t in row['intervals']]
        width=row['width'];count=Counter(s.lane for s in jobs)
        if shape is None:shape=(width,count)
        if shape!=(width,count):raise ValueError('different assignment counts')
        q=break_down(jobs,wall=row['wall'],clients=width)
        data[condition].append(q)
        overall.update(groups=1,clients=len(jobs),inputs=q['controls'],usable=q['usable'],deaths=q['stops'])
    if len({len(v)for v in data.values()})!=1 and not allow_unequal:raise ValueError('unbalanced')
    ratios={a+' / '+b:ratio(data[b],data[a])for a,b in (('immediate','group'),('independent','immediate'),('independent','group'))
        if a in data and b in data and len(data[a])==len(data[b])}
    return dict(totals=dict(overall),contrasts=ratios,cohorts=dict(data))

def interrupted(groups,split):
    """No pooling across a stopped cohort. The three arms share only order one."""
    first=['independent','group','immediate']
    labels=[r['condition']for r in groups]
    if labels not in (first,first+['group','independent']):raise ValueError('timing support')
    if not split or split['condition']!='immediate'or split['reason']!='resource_hold':
        raise ValueError('interruption must be visible')
    assigned=split['assigned']
    if type(assigned)is not int or assigned!=6:raise ValueError('split count')
    observed=split['clients']
    seen=set();c=Counter()
    for i,n,u,status in observed:
        if type(i)is not int or not 1<=i<=assigned or i in seen:raise ValueError('ticket')
        if type(n)is not int or type(u)is not int or not 0<=u<=n or n<=0:raise ValueError('split observations')
        if status not in ('budget','death','stop','partial'):raise ValueError('split status')
        seen.add(i);c.update(clients=1,inputs=n,usable=u,partial=int(status=='partial'))
    if c['partial']!=1:raise ValueError('missing observed prefix')
    for item in groups:
        if item['width']!=2 or len(item['intervals'])!=assigned:raise ValueError('complete group expected')
    data=study(groups,allow_unequal=True);subset=study(groups[:3])
    totals=data['totals'];del data['contrasts']
    both=study([g for g in groups if g['condition']!='immediate'])if len(groups)==5 else None
    all0=dict(planned=36,started=totals['clients']+c['clients'],partial=c['partial'],split_started=c['clients'],
             not_started=36-totals['clients']-c['clients'],timed_groups=len(groups),
             controls_including_partial=totals['inputs']+c['inputs'],observations_including_partial=totals['usable']+c['usable'])
    return dict(totals=all0,split=dict(c),complete_only=data,first_order=subset['contrasts'],
                two_orders=both['contrasts']if both else None)

def main():
    path=Path(__file__).resolve().parent/'data/queue-intervals.json'
    blob=json.loads(path.read_bytes());r=interrupted(blob['groups'],blob['split'])
    if r['totals']!=blob['expected']:raise ValueError('dataset coverage')
    return r
if __name__=='__main__':print(json.dumps(main(),sort_keys=True,indent=1))
