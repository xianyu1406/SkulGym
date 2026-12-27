"""Balanced crossover of unequal widths under identical controls per client."""
from pathlib import Path
from statistics import geometric_mean
import json,math,sys

ORDER=(7,8,8,7,8,7,7,8)
def require(ok,text):
    if not ok:raise ValueError(text)
def assess(rows):
    require(tuple(z['width']for z in rows)==ORDER and len({z['id']for z in rows})==len(rows),'order')
    result=[];factors=('active_hz','cold_hz','cpu_per10k','p99','peak','simultaneous','overlap')
    for t in rows:
        require(t['per_actor']==rows[0]['per_actor']and
          t['frames']==t['per_actor']*t['width']==t['physics']==t['callbacks']and t['per_actor']>0 and
          0<t['active']<=t['inclusive']and 0<t['overlap']<=1.000001 and
          0<t['peak']<=t['simultaneous']<=t['peak']*t['width']+.2 and t['eligible'],'coverage')
        require(math.isclose(t['frames']/t['active'],t['active_hz'],rel_tol=1e-9)and
          math.isclose(t['frames']/t['inclusive'],t['cold_hz'],rel_tol=1e-9)and
          all(math.isfinite(t[k])and t[k]>0 for k in factors),'rates')
    for i in range(0,len(rows),2):
        pair=sorted(rows[i:i+2],key=lambda t:t['width'])
        a,b=pair
        result.append(dict(start=rows[i]['width'],ratios={k:b[k]/a[k]for k in factors}))
    def ratio(pairs):return {k:geometric_mean(t['ratios'][k]for t in pairs)for k in factors}
    changes=ratio(result)
    halves={str(n):ratio([q for q in result if q['start']==n])for n in (7,8)}
    levels={str(n):{k:geometric_mean(t[k]for t in rows if t['width']==n)for k in factors}for n in (7,8)}
    decisions={}
    for goal in ('active_hz','cold_hz'):
        margin=changes[goal];near=abs(margin-1)<=.03
        direction=all((part[goal]-1)*(margin-1)>0 for part in halves.values())
        if near:choice=7 if changes['simultaneous']>=1 else 8
        elif direction:choice=8 if margin>1 else 7
        else:choice=None
        decisions[goal]=dict(width=choice,same_direction=direction,near_tie=near,
            count_greater=sum(t['ratios'][goal]>1 for t in result),marginal_efficiency=margin*7/8)
    return dict(pairs=result,change=changes,both_orders=halves,levels=levels,choice=decisions)
if __name__=='__main__':
    for arg in sys.argv[1:]:
        doc=json.loads(Path(arg).read_bytes())
        require(doc['summary']==assess(doc['rows']),'result')
        print(doc['summary']['choice'])
