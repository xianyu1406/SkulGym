"""Timing-aware disagreement atlas. Different probes do not all refer to the same tick edge.
This is a mechanism diagnostic, not causal attribution and not a controller policy.
"""
from engine_run import *
from itertools import combinations
from collections import Counter,defaultdict
from evidence import Trace
import numpy as np

PRE={'rng':['randomA','randomB','randomC','randomD'],'clock':['delta','fixedDt','speed'],'in_room':['room']}
POST={'position':['px','py','vx','vy','floor'],'health':['hp','hpmax','taken'],'combat':['damage','kills','bosses'],
      'inventory':['gold','bone'],'out_room':['roomNext','seed']}
EXTRA={'repeat':['inputRepeat'],'double':['inputDouble'],'game_clock':['globalDt'],'clear':['inputClear']}
BIND=['held','sampled','pressed','released','mask']

def first(mask):
    i=np.flatnonzero(mask)
    return int(i[0])if i.size else None

def locate(x,y):
    n=min(x.num,y.num)
    must(n>=1 and x.spec['case']==y.spec['case'],'different initial profiles')
    def mismatch(fields):
        return first(np.logical_or.reduce([x(k)[:n]!=y(k)[:n]for k in fields]))
    before={k:mismatch(v)for k,v in PRE.items()}
    after={k:mismatch(v)for k,v in POST.items()}
    other={k:mismatch(v)for k,v in EXTRA.items()}
    delivered=mismatch(BIND)
    step=first((x('fixedNext')[:n]-x('fixed')[:n])!=(y('fixedNext')[:n]-y('fixed')[:n]))
    after['physics']=step
    marks=[(2*t,k)for k,t in before.items()if t is not None]+[(2*t+1,k)for k,t in after.items()if t is not None]
    boundary=min((i for i,k in marks),default=None)
    if boundary is None:category='shorter tail'if x.num!=y.num else 'no projected split'
    else:category='+'.join(sorted(k for i,k in marks if i==boundary))
    frame=boundary//2 if boundary is not None else None
    brief=None
    if frame is not None:
        i=frame
        brief=dict(tick=i,edge='after'if boundary%2 else'before',
          rng_before_equal=before['rng']is None or before['rng']>i,
          health_once=[float(q('hp')[i])for q in (x,y)],output_at_tick=[float(q('damage')[i])for q in (x,y)],
          game_clock_edge=[float(q('delta')[i])for q in (x,y)],moving=[int(q('fixedNext')[i]-q('fixed')[i])for q in (x,y)])
    return dict(n=n,first=frame,where=category,observable=brief,issued_or_delivered=delivered,
        initial_rng_equal=before['rng']!=0,before=before,after=after,additional=other,
        ancillary_precedes={k:None if t is None or frame is None else t<frame for k,t in other.items()})

def diagnose(name,input_name,output):
    e=envroot('SKUL_EVIDENCE');base=e/'核验'/(slug(input_name)+'.json')
    summary=read(base);spec=e/'work'/(slug(name)+'.json');s=read(spec)
    must(sha(spec)==summary['study']and len(summary['rows'])==len(s['blocks']),'study')
    counts=defaultdict(Counter);labels=defaultdict(Counter);entries=[]
    for z in summary['rows']:
        i=z['index'];r=s['jobs'][4*i:4*i+4];views=[]
        for j,row in enumerate(r):
            t=Trace(e/'实验'/row[0]/'slot01')
            must(sha(t.slot/'meter-000.f64')==z['records'][j]['metrics']['lanes'][0]['meter'],'projection changed')
            views.append(t)
        for p in z['comparisons']:
            a,b=p['left'],p['right'];tag=p['kind'];v=locate(views[a],views[b])
            must(v['issued_or_delivered']is None and (v['n']if v['first']is None else v['first'])==p['prefix'],'first edge agreement')
            r0=counts[tag];r0['pairs']+=1;r0['rng_diff_at_start']+=int(not v['initial_rng_equal'])
            r0['within_prefix_split']+=int(v['first']is not None)
            r0['early_or_missing']+=int(p['missing']>0)
            r0['first_before_damage']+=int(v['before']['rng'] is not None and
                      (v['after']['combat']is None or v['before']['rng']<=v['after']['combat']))
            r0['first_only_combat_same_pre_rng']+=int(v['where']=='combat'and v['observable']['rng_before_equal'])
            for k,m in v['additional'].items():
                r0[k+'_any']+=int(m is not None);r0[k+'_prior']+=int(v['ancillary_precedes'][k]is True)
            labels[tag][v['where']]+=1
            entries.append(dict(index=i,scenario=z['room'],pair=[a,b],kind=tag,**v))
    save(e/'核验'/(slug(output)+'.json'),dict(method=sha(Path(__file__)),study=sha(spec),input=sha(base),pairs=entries,counts=counts,first_fields=labels,
         scope='RNG and time are recorded before the action. Health, position and total impact are observed after its Unity update. A prior marker cannot be inferred to cause later behavior. Pairwise comparisons within a start are dependent.'))
    for k in sorted(labels):print(k,dict(counts[k]),labels[k].most_common(7))
if __name__=='__main__':diagnose(*sys.argv[1:4])
