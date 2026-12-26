"""Public workflow proof from private save reopens. Summaries never authenticate a save."""
from __future__ import annotations
import json,sys,math
from pathlib import Path
def check(v,k):
    if not v:raise ValueError(k)
def digest(v):
    return isinstance(v,str) and len(v)==64 and set(v)<=set('0123456789abcdef')
def tally(rows):
    check(rows,'empty group')
    seen=set();source=set();labels=set();episodes=clients=frames=wins=met=0
    cpu=elapsed=0.;peak=0.;low={};details=[]
    for b in rows:
        check(digest(b['receipt'])and b['receipt']not in source and b['start']not in labels,'chain')
        source.add(b['receipt']);labels.add(b['start'])
        q=b['attempts'];g=b['guards']
        check(0<len(q)<=b['limit'] and len(g)==1+2*len(q),'read and reopen each run')
        check(type(b['met'])is bool and b['met']==q[-1]['success'],'last reported goal')
        for h in g:
            check(h['samples']>=1 and all(math.isfinite(h[x])and h[x]>0 for x in ('peak','cpu','elapsed')),'host costs')
            for k,x in h['minima'].items():
                check(math.isfinite(x)and x>0,'host reading')
                low[k]=min(low.get(k,x),x)
            cpu+=h['cpu'];elapsed+=h['elapsed'];peak=max(h['peak'],peak)
        clients+=len(g);met+=int(b['met'])
        n=0;total=0;last=None
        for i,v in enumerate(q,1):
            check(digest(v['source']) and v['source']not in seen and i==v['ordinal'],'individual episode')
            seen.add(v['source'])
            check(v['cold_verified'] is True and v['controller_frames']>0 and type(v['controller_frames'])is int,'episode evidence')
            check(type(v['continued'])is bool and type(v['success'])is bool and (not v['success']or i==len(q)),'stopped before another departure')
            if last is not None:
                check(all(last[k+'_after']==v[k+'_before']for k in ('witch','rescue','gear','tutorial','wins')),'broken chain')
            if v['terminal']=='victory':
                check(v['health']>0 and v['game_result']is True and
                    (v['planned']<0 or v['wins_after']>v['wins_before']),'ending evidence')
                n+=1
            total+=v['controller_frames'];last=v
        details.append(dict(start=b['start'],attempts=len(q),game_victories=n,goal=b['met'],controls=total))
        wins+=n;episodes+=len(q);frames+=total
    return dict(clients=clients,attempts=episodes,victories=wins,met=met,controls=frames,chains=details,
                process_cpu=cpu,monitored_seconds=elapsed,peak_private=peak,minima=low)
def evaluate(x):
    check(x['schema']=='native-campaigns/v1'and digest(x['profile'])and digest(x['validator']),'audit')
    z=tally(x['campaigns']);check(z==x['summary'],'tally')
    return z
if __name__=='__main__':print(evaluate(json.loads(Path(sys.argv[1]).read_bytes())))
