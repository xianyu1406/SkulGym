"""Accounting for inclusive frame costs at an unchanged controller boundary."""
from __future__ import annotations
import math,json,sys
from pathlib import Path
from collections import defaultdict
from actor_scaling import evaluate,require
COST=('read','plan','record','other','next')
def summary(data,speed):
    totals=evaluate(speed)
    ids={g['proof']:g for g in speed['groups']}
    require(data['schema']=='actor-windows/v1'and len(ids)==len(data['rows']),'cohorts')
    profiles=defaultdict(list)
    for g in data['rows']:
        r=ids.pop(g['source'],None)
        require(r is not None and sorted(g['receipts'])==sorted(t['frame_log']for t in r['lanes']),'members')
        require(g['n']==r['frames'] and math.isclose(g['sum']/g['frequency']/g['n']*1e6,r['percentiles']['mean'],rel_tol=1.e-9),'mean')
        require(type(g['frequency'])is int and g['frequency']>0,'ticks')
        require(g['sum']>=g['tail']>0 and g['n']>=g['tail_n']>=math.ceil(g['n']*.01),'tail')
        for field,part in [('all','sum'),('slow','tail')]:
            xs=g[field]
            require(set(xs)==set(COST)and all(type(v)is int and v>=0 for v in xs.values())and sum(xs.values())==g[part],'component closure')
        require(all(g['all'][k]>=g['slow'][k]for k in COST),'subset')
        profiles[r['case'],r['width']].append(g)
    require(not ids and sum(g['n']for g in data['rows'])==totals['frames'],'coverage')
    out={}
    for (case,n),gs in sorted(profiles.items()):
        def read(stage,col):return sum(g[stage][col]*1.e6/g['frequency']for g in gs)
        entries=sum(t['n']for t in gs);tail=sum(t['tail_n']for t in gs)
        avg={k:read('all',k)/entries for k in COST}
        high={k:read('slow',k)/tail for k in COST}
        out.setdefault(case,{})[str(n)]=dict(count=entries,slow=tail,mean_us=avg,tail_us=high,
              share=sum(high.values())*tail/(sum(avg.values())*entries),
              observation=avg['read']/sum(avg.values()),plan=avg['plan']/sum(avg.values()))
    return out
def load(data,speed):
    ans=summary(data,speed)
    require(ans==data['result'],'accounting')
    return ans
def build(speed,e,studies):
    from actor_review import load_actor
    from engine_run import sha,read
    import numpy as np
    result=[]
    by_source={row['receipt']:row for f in studies for row in read(f)['groups']}
    for r in speed['groups']:
        actual=by_source.pop(r['proof']);samples=[];evidence=[];ticks=set()
        for y in r['lanes']:
            p=e/'实验'/actual['label']/('slot%02d'%y['slot'])
            h=sha(p/'actor.f64');require(h==y['frame_log'],'digest')
            evidence.append(h)
            a,hz,_,_=load_actor(p);ticks.add(hz)
            total=np.diff(np.r_[0,a['end']])
            require(len(total)==y['n']and np.all(total>0),'intervals')
            parts=[a[k]for k in ('reading','planning','journal')]
            parts.extend([a['work']-sum(parts),total-a['work']])
            mat=np.vstack(parts)
            require(np.all(mat>=0)and np.all(mat==np.floor(mat))and np.array_equal(mat.sum(axis=0),total),'partition')
            samples.append(mat.astype(np.int64))
        require(len(ticks)==1,'frequency')
        frequency=next(iter(ticks));m=np.hstack(samples);dt=m.sum(axis=0)
        check=dt*1e6/frequency
        require(math.isclose(float(np.percentile(check,99)),r['percentiles']['p99'],rel_tol=1.e-10),'percentile')
        tail=check>=r['percentiles']['p99']
        def convert(t):return {k:int(v)for k,v in zip(COST,t.sum(axis=1))}
        result.append(dict(source=r['proof'],receipts=evidence,frequency=frequency,n=len(dt),tail_n=int(tail.sum()),
          sum=int(dt.sum()),tail=int(dt[tail].sum()),all=convert(m),slow=convert(m[:,tail])))
    require(not by_source,'not all groups')
    doc=dict(schema='actor-windows/v1',rows=result,
        scope='Per-batch slowest percent of complete control intervals including ties. Sensor, planning and record regions are measured as nested elapsed wall time. Other contains Unity, bridge and instrumentation. Next contains the gap after acknowledgement. Absolute times cannot be subtracted from a different workload or converted into isolated engine costs.')
    doc['result']=summary(doc,speed)
    return doc
if __name__=='__main__':
    d,s=[json.loads(Path(n).read_bytes())for n in sys.argv[1:3]]
    for case,table in load(d,s).items():
        for w,v in table.items():print(case,w,'read %.2f us plan %.2f us tail cost %.2f%%'%(v['mean_us']['read'],v['mean_us']['plan'],v['share']*100))
