"""Anonymous parallel launch and exit durations. Recompute overlap and wall-time rates."""
from pathlib import Path
from statistics import geometric_mean
from collections import defaultdict,Counter
from cohort_contract import Segment,combine,ratio
import json

def reconstruct(groups):
    rows=defaultdict(lambda:defaultdict(list));totals=Counter()
    for x in groups:
        stage,lanes,span,dispatch,width=x
        if type(stage)is not str or not stage:raise ValueError('workload identifier')
        members=[Segment(i+1,*row)for i,row in enumerate(lanes)]
        q=combine(members,inclusive=span,dispatch=dispatch,expected_width=width)
        totals.update(clients=width,controls=q['controls'],usable=q['usable'],groups=1)
        rows[stage][width].append(q)
    outputs={}
    for stage,series in sorted(rows.items()):
        result=outputs[stage]={}
        if 1 not in series:raise ValueError('single client required')
        for n,v in sorted(series.items()):
            speed=ratio(v,series[1],'control_hz');combat=ratio(v,series[1],'combat_hz')
            inclusive=ratio(v,series[1],'combat_inclusive');dispatch=ratio(v,series[1],'dispatch_combat')
            def avg(key):
                z=[t[key]for t in v]
                return geometric_mean(z)if min(z)>0 else 0.
            result[str(n)]=dict(runs=len(v),speed=speed,efficiency=speed/n,combat=combat,inclusive=inclusive,dispatch=dispatch,
                                overlap=avg('overlap'),controls=avg('control_hz'),usable=avg('combat_hz'))
    return dict(overall=dict(totals),rates=outputs)
def main():
    p=Path(__file__).resolve().parent/'data/parallel-work.json';s=json.loads(p.read_bytes())
    q=reconstruct(s['groups'])
    if q['overall']!=s['expected']:raise ValueError('denominator check')
    return q
if __name__=='__main__':print(json.dumps(main(),sort_keys=True,indent=1))
