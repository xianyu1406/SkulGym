"""Long autonomous throughput and host costs. Never treats alternate outcomes as equal input."""
from room_memory import budget,summarize
from cohort_contract import Segment,combine
import statistics,math

def check(ok,why):
    if not ok:raise ValueError(why)
def aggregate(trials,monitor,wall,dispatch,n):
    check(len(trials)==n and len({t['meter']for t in trials})==n,'cohort')
    segments=[];cpu=0.;constant=valid=forecast=0;details=[]
    for i,t in enumerate(trials,1):
        check(t['slot']==i and type(t['n'])is int and 0<t['n']<=t['budget'] and
           0<t['elapsed']and math.isclose(t['end']-t['start'],t['elapsed'],abs_tol=.000001),'actor window')
        check(t['cause']in ('victory','death','budget','stop')and
             (t['cause']!='budget'or t['n']==t['budget']),'termination')
        check(t['decided']<=t['n']and 0<=t['not_confirmed']<=t['n']and t['cpu']>0 and
            0<=t['open_static']<=t['n']and t['controls_in_combat']<=t['confirmed_in_combat']<=t['n'],'exposure')
        valid+=t['n']-t['not_confirmed'];constant+=t['open_static'];forecast+=t['decided'];cpu+=t['cpu']
        segments.append(Segment(i,t['start'],t['end'],t['n'],t['controls_in_combat'],t['cause']))
        details.append(dict(slot=i,frames=t['n'],terminal=t['cause'],reached=t['room'],bosses=t['bosses'],
            rate=t['n']/t['elapsed'],p99=t['p99'],heap=t['max_heap'],samples=t['heap_observations']))
    q=combine(segments,inclusive=wall,dispatch=dispatch,expected_width=n)
    m=summarize(monitor)
    check(q['controls']==m['total']and n==m['width']and [v['n']for v in trials]==[s['frames']for s in m['rows']],'telemetry')
    return dict(width=n,actual=m['total'],confirmed=valid,all_confirmed=valid==m['total'],combat=q['usable'],forecast=forecast,
       controls_hz=q['control_hz'],cold=q['inclusive_hz'],with_driver=q['dispatch_hz'],valid_hz=valid/q['active'],
       exposed=q['combat_hz'],overlap=q['overlap'],cpu10k=cpu*10000/m['total'],cpu=cpu,active=q['active'],
       quiet=constant,mean_lane_p99=statistics.mean(v['p99']for v in trials),pressure=m['pressure'],peak=m['highest'],
       simultaneous=m['coincident'],details=details,progress=[v['cause']for v in trials])
def feasible(entries,n):
    """Use the original live floor until at least four groups and four full intervals exist."""
    if len(entries)<4 or sum(t['n']==t['budget']for x in entries for t in x['lanes'])<4:return None
    check([x['width']for x in entries]==list(range(1,n)),'qualification order')
    check(all(t['qualified']and t['advance']and t['summary']['all_confirmed']and not t['summary']['pressure']for t in entries),'evidence')
    return max(t['summary']['peak']for t in entries)
def decision(summary,prior=None):
    # A valid observation is retained even when this evidence does not justify expansion.
    counts=[t['frames']==0 or t['terminal']=='stop'for t in summary['details']]
    good=not summary['pressure']and summary['all_confirmed']and not any(counts)
    changed=None
    if prior is not None:
        changed={k:summary[k]/prior[k] if prior[k]>0 else None for k in ('controls_hz','exposed','cold','cpu10k','mean_lane_p99')}
    permit=good and summary['width']<6 and summary['combat']>0
    if changed:
        permit=(permit and changed['controls_hz']>1.03 and changed['exposed'] is not None and
           changed['exposed']>=.95 and max(changed['cpu10k'],changed['mean_lane_p99'])<=1.25)
    return dict(qualified=good,advance=bool(permit),relative=changed)
