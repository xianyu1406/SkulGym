"""Separate real controls, fixed-step exposure and observed progress. No speed attribution across unequal traces."""
from pathlib import Path
import math,sys,json

def require(x,m):
    if not x:raise ValueError(m)
def summary(rows):
    first=rows[0];n=first['width']
    require(len(rows)==n and {q['slot']for q in rows}==set(range(1,n+1))and
            len({q['meter']for q in rows})==n,'membership')
    require(all(q['case']==first['case']and q['mode']==first['mode']and q['width']==n and
        q['controls']>0 and 0<=q['combat']<=q['controls']and q['fixed']>=0 and q['cpu']>=0 and
        q['end']>q['start']>=0 and q['timer_in']>=0 and q['timer_out']>=0 and q['terminal']in ('budget','stop','victory','death')for q in rows),'conditions')
    total=lambda k:sum(q[k]for q in rows)
    wall=max(q['end']for q in rows)-min(q['start']for q in rows)
    full=first['inclusive'];verify=all(q['inclusive']==full for q in rows)
    require(verify and full>=wall>0,'start and shutdown')
    controls=total('controls');phys=total('fixed')
    # An earlier terminal can leave a valid input count and no comparable
    # progress-clock endpoint. Never fill a missing suffix with zero-valued frames.
    deltas=[q['timer_out']-q['timer_in']for q in rows]
    valid=all(t>=0 for t in deltas)
    progress=sum(deltas)if valid else None
    return dict(width=n,labels=[q['terminal']for q in rows],controls=controls,physics=phys,active=wall,inclusive=full,active_hz=controls/wall,
       inclusive_hz=controls/full,unblocked_combat_hz=total('combat')/wall,physics_hz=phys/wall,
       cpu_per10k=total('cpu')*10000/controls,timer_fraction=progress*60/controls if valid else None,
       observed_s=progress,net_timer_hz=progress/wall if valid else None,net_inclusive=progress/full if valid else None,
       normalized_60hz=controls/wall/60,nominal_physics=phys/controls,
       intervals=sum(q['end']-q['start']for q in rows),minimum_room=min(q['room']for q in rows),maximum_room=max(q['room']for q in rows))
def contrast(base,current):
    require(len(base)==1 and current and base[0]['case']==current[0]['case'],'one lane reference')
    a,b=summary(base),summary(current);x=b['active_hz']/a['active_hz']
    result=dict(controls=x,inclusive=b['inclusive_hz']/a['inclusive_hz'],width_efficiency=x/b['width']if base[0]['mode']==current[0]['mode']else None)
    if a['net_timer_hz']and b['net_timer_hz']is not None:
        ratio=b['timer_fraction']/a['timer_fraction']
        result.update(net=b['net_timer_hz']/a['net_timer_hz'],timer_per_control=ratio)
        require(math.isclose(x*ratio,result['net'],rel_tol=1e-9),'time decomposition')
    return result
def verify_report(d):
    require(d['schema']=='observed-session-scales/v1','schema')
    seen=set()
    for g in d['runs']:
        require(g['source']not in seen and summary(g['lanes'])==g['totals'],'proof')
        seen.add(g['source'])
        if 'comparison'in g:
            anchor,=[x for x in d['runs']if x['source']==g['comparison']['source']]
            require(contrast(anchor['lanes'],g['lanes'])==g['comparison']['ratios']and anchor is not g,'baseline')
    return len(seen)
if __name__=='__main__':
    for file in sys.argv[1:]:
        q=json.loads(Path(file).read_bytes())
        print(verify_report(q),[x['totals']['net_timer_hz']for x in q['runs']])
