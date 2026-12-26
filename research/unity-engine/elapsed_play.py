"""Do not equate issuing 60 controls with advancing one in-game second.

An end-point integer time is only a net reading unless timestamps from the
same run also check for resets. Use elapsed wall time for throughput.
"""
from __future__ import annotations
from pathlib import Path
import json,sys,math
from collections import defaultdict

def must(x,w):
    if not x:raise ValueError(w)
def align(points,nominal=60):
    must(len(points)>=2 and type(nominal)is int and nominal>0,'clock')
    q=points[0];must(q['tick']==q['wall']==0,'initial')
    steps=0;positive=negative=0;clocks=0.;resets=0;segments=[]
    for i,p in enumerate(points):
        must(type(p['tick']) is int and type(p['play'])is int and p['play']>=0 and math.isfinite(p['wall']),'read')
        if not i:continue
        dt=p['tick']-q['tick'];elapsed=p['wall']-q['wall'];delta=p['play']-q['play']
        must(dt>0 and elapsed>0,'time')
        if delta<0:resets+=1
        positive+=max(0,delta);negative+=max(0,-delta)
        steps+=dt;clocks+=elapsed
        if 'region'in p and 'region'in q:
            segments.append(dict(start=q['tick'],end=p['tick'],boundary=p['region']!=q['region'],
                seconds=elapsed,positive=max(0,delta),drop=max(0,-delta)))
        q=p
    net=points[-1]['play']-points[0]['play'];must(net==positive-negative and math.isclose(clocks,points[-1]['wall']),'ledger')
    return dict(controls=steps,nominal=nominal,hz=steps/clocks,control_multiple=steps/nominal/clocks,
         integer_change=net,seen_growth=positive,seen_drop=negative,decreases=resets,observations=len(points),
         net_per_second=net/clocks if not resets else None,progress_fraction=net*nominal/steps if not resets else None,
         two_endpoints=len(points)==2,wall=clocks,segments=segments)
def aggregate(doc):
    must(doc['schema']=='engine-clock-comparison/v1'and doc['rows'],'schema')
    groups=defaultdict(list);keys=set()
    for r in doc['rows']:
        must(r['receipt']not in keys and len(r['receipt'])==64,'duplicate')
        keys.add(r['receipt']);row=align(r['points'])
        must(row['controls']==r['frames'] and r['start_stop']>=row['wall']and row['hz']>0 and
            row['integer_change']>=0 and row['two_endpoints'],'job')
        groups[r['case'],r['method']].append((row,r['start_stop']))
    table={}
    for (case,arm),pairs in sorted(groups.items()):
        wall=sum(v['wall']for v,_ in pairs);total=sum(c for _,c in pairs)
        n=sum(v['controls']for v,_ in pairs);ticks=sum(v['integer_change']for v,_ in pairs)
        table.setdefault(case,{})[arm]=dict(attempts=len(pairs),total=n,active_seconds=wall,seconds_including_start=total,
             control_rate=n/wall,control_multiple=n/60/wall,observed_play=ticks,net_per_second=ticks/wall,
             net_including_start=ticks/total,observed_per_nominal=60*ticks/n)
    return table
def verify(x):
    q=aggregate(x);must(q==x['summary'],'totals');return q
if __name__=='__main__':
    for k,d in verify(json.loads(Path(sys.argv[1]).read_bytes())).items():
        for m,r in d.items():print(k,m,r['total'],round(r['control_multiple'],3),round(r['net_per_second'],3))
