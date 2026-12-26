"""Select an empirical compromise for a declared load. Never ranks games by outcome."""
import math

def choose(rows,goal,max_clients,threshold=.03):
    if not rows or goal not in ('throughput','cold','single')or type(max_clients)is not int or max_clients<1:
        raise ValueError('selection scope')
    if not 0<=threshold<=.10:raise ValueError('tolerance')
    keys=set();candidates=[]
    for r in rows:
        key=(r['width'],r['depth'])
        if key in keys or type(key[0])is not int or type(key[1])is not int or min(key)<1:raise ValueError('configuration')
        keys.add(key)
        if r.get('problems')or not r.get('qualified')or r['width']>max_clients:continue
        if goal=='single'and r['width']!=1:continue
        if any(type(r[k])not in (float,int)or not math.isfinite(r[k])or r[k]<=0 for k in ('active_hz','cold_hz','cpu10k','p99','group_private')):raise ValueError('metrics')
        if r['cold_hz']>r['active_hz']or r['batches']<2:raise ValueError('evidence')
        candidates.append(r)
    if not candidates:return None
    key='cold_hz'if goal=='cold'else'active_hz'
    best=max(r[key]for r in candidates)
    close=[r for r in candidates if r[key]>=(1-threshold)*best]
    pick=min(close,key=lambda r:(r['cpu10k'],r['p99'],r['group_private'],r['width'],r['depth']))
    return dict(goal=goal,comparison=key,best_observed=best,tolerance=threshold,retained=len(close),choice=pick)
