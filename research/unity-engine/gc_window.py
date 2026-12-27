"""Relate sampled managed collection increments to adjacent intervals, without changing the runtime."""
import math,statistics,json,sys
from pathlib import Path
from collections import defaultdict
def check(ok,why):
    if not ok:raise ValueError(why)
def mask(n,at,radius):
    check(n>0 and radius>=0 and all(type(i)is int and 0<=i<n for i in at),'event range')
    return sorted({j for i in at for j in range(max(i-radius,0),min(n,i+radius+1))})
def pair(members):
    verify=set()
    for row in members:
        delay=row['interval'];idx=row['indices']
        check(row['id']not in verify and len(delay)>0 and all(math.isfinite(v)and v>0 for v in delay)
            and idx==sorted(set(idx))and len(idx)<=row['count']and row['count']>=0,'input evidence')
        verify.add(row['id'])
    grouped=defaultdict(list)
    for t in members:
        grouped[t['work'],tuple(t['cpu'])].append(t)
    result=[]
    for rows in grouped.values():
        n=len(rows[0]['interval'])
        check(all(len(r['interval'])==n and r['case']==rows[0]['case']for r in rows),'duration')
        expanded={r['id']:set(mask(n,r['indices'],1))for r in rows}
        for r in rows:
            v=r['interval'];p99=sorted(v)[math.ceil(.99*n)-1];tail={j for j,a in enumerate(v)if a>=p99}
            data={k:x for k,x in r.items()if k not in ('interval','indices','cpu')}
            data.update(n=n,elapsed=math.fsum(v),tail=len(tail),p99=p99,events=len(r['indices']),windows=[])
            for i in sorted(expanded[r['id']]):
                alternatives=defaultdict(list)
                for other in rows:
                    if other['batch']!=r['batch']and i not in expanded[other['id']]:
                        alternatives[other['batch']].append(other['interval'][i])
                normal=[statistics.median(q)for q in alternatives.values()]
                data['windows'].append(dict(index=i,core=i in r['indices'],us=v[i],other_batches=len(normal),
                     median=statistics.median(normal)if normal else None))
            result.append(data)
    return result
def summarize(rows):
    pools=defaultdict(list);seen=set()
    for row in rows:
        check(row['id']not in seen and row['n']>0 and 0<row['elapsed'] and 0<row['tail']<=row['n'],'source')
        seen.add(row['id']);pools[row['case']].append(row)
        win=row['windows'];core=[z['index']for z in win if z['core']]
        check(len(core)==row['events']<=row['count']and [z['index']for z in win]==mask(row['n'],core,1),'partition')
        check(all((z['median']is not None)==(z['other_batches']>0)and z['us']>0 and
            (z['median']is None or z['median']>0)for z in win),'matching')
        check(sum(z['us']for z in win)<=row['elapsed']+1e-4,'coverage')
    outcomes={}
    for case,s in pools.items():
        elapsed=math.fsum(a['elapsed']for a in s);n=sum(a['n']for a in s);tail=sum(a['tail']for a in s)
        cells={}
        for window in ('core','wider'):
            z=[v for item in s for v in item['windows']if v['core']or window=='wider']
            matched=[v for v in z if v['median']is not None]
            delta=[v['us']-v['median']for v in matched]
            upper=math.fsum(v['us']for v in z);signed=math.fsum(delta);optimistic=math.fsum(max(0.,d)for d in delta)
            large=sum(v['us']>=item['p99']for item in s for v in item['windows']if v['core']or window=='wider')
            cells[window]=dict(members=len(z),matched=len(matched),unknown=len(z)-len(matched),
                local_s=upper/1e6,scope=upper/elapsed,interval_fraction=len(z)/n,tail_intersection=large,
                tail_fraction=large/tail,signed_s=signed/1e6,positive_s=optimistic/1e6,positive_fraction=optimistic/elapsed,
                median_signed_us=statistics.median(delta)if delta else None)
        outcomes[case]=dict(processes=len(s),intervals=n,worker_s=elapsed/1e6,tail=tail,
            any_increment=sum(a['count']>0 for a in s),increments=sum(a['count']for a in s),trigger_windows=sum(a['events']for a in s),
            disagree=sum(a.get('different',0)for a in s),windows=cells)
    return outcomes
if __name__=='__main__':
    for path in sys.argv[1:]:
        source=json.loads(Path(path).read_bytes())
        check(source['summary']==summarize(source['rows']),'recheck')
        print(source['summary'])
