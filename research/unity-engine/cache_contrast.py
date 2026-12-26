"""Check treatment matching, rate/cost contrasts and timing denominators without the private game."""
from native_capacity_export import reconstruct
import sys,json,math,statistics
from pathlib import Path
from collections import Counter

def check(ok,why):
    if not ok:raise ValueError(why)
def measure(data):
    left,right=data['baseline'],data['local']
    check(left['sources']==right['sources'] and len(left['sources'])>0,'reference')
    seen=set();schedule={};load=None
    for key,side in [('os',left),('group',right)]:
        check(side['schema']=='native-capacity/1'and side['stats']==reconstruct(side['batches']),'measurements')
        for r in side['batches']:
            name=(r['study'],r['order']);current=r['load'].copy()
            check(current.pop('placement')==key and current['scene']==data['case']and current['cold_depth']==1,'scope')
            if load is None:load=current
            check(load==current and name not in schedule,'settings')
            schedule[name]=(key,r)
            for s in r['lanes']:
                check(s['digest']not in seen,'duplicate client')
                seen.add(s['digest'])
    check(set(left['stats'])==set(right['stats'])==set(data['paired']),'widths')
    widths={};pcount=0;frames=0
    for w in sorted(data['paired']):
        rows=[s for k,s in sorted(schedule.items())if s[1]['width']==int(w)]
        keys=[k for k,_ in rows]
        check(keys in (['os','group','group','os'],['group','os','os','group']),'counterbalance')
        pcount+=len(rows)
        frames+=sum(v['width']*v['load']['inputs']for _,v in rows)
        effects={}
        for attr in ('rate','cold','cpu_per10k','p95','p99','aggregate_peak','peak'):
            def value(r):
                n=r['width']*r['load']['inputs']
                if attr=='rate':return n/r['active']
                if attr=='cold':return n/r['inclusive']
                if attr=='cpu_per10k':return 10000*sum(z['cpu']for z in r['lanes'])/n
                return r[{'aggregate_peak':'sum_private','peak':'private'}.get(attr,attr)]
            sets=[{k:value(r)for k,r in rows[start:start+2]}for start in (0,2)]
            ratios=[v['group']/v['os']for v in sets]
            target=data['paired'][w][attr]
            check(len(target['individual'])==2 and all(math.isclose(a,b,rel_tol=1e-10)for a,b in zip(ratios,target['individual'])),'pair')
            ratio=statistics.geometric_mean(ratios)
            check(math.isclose(ratio,target['ratio'],rel_tol=1.e-10),'mean')
            effects[attr]=dict(ratio=ratio,individual=ratios)
        accepted=effects['rate']['ratio']>1 and all(effects[k]['ratio']<=1.05 for k in ('p99','cpu_per10k'))
        widths[w]=dict(eligible=accepted,effects=effects,baseline=left['stats'][w],candidate=right['stats'][w])
    check(pcount==len(schedule),'whole group')
    return dict(case=data['case'],clients=len(seen),batches=len(schedule),frames=frames,rows=widths)
if __name__=='__main__':
    for path in sys.argv[1:]:
        v=measure(json.loads(Path(path).read_bytes()))
        print(v['case'],v['clients'],v['frames'])
        for width,r in v['rows'].items():
            print(width,r['eligible'],'active / inclusive / CPU / P99 / memory change %',
               *[round((r['effects'][k]['ratio']-1)*100,2)for k in ('rate','cold','cpu_per10k','p99','peak')])
