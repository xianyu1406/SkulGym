"""Compare the exposed running damage total with receiver-side damage and HP.
All formulas here are tests, never game code, labels or policy replacements.
"""
from order_watch import *
from collections import Counter,defaultdict
from engine_run import stamp
import math

def stats(t):
    groups=defaultdict(list)
    for x in events(t):groups[int(x['tick'])].append(x)
    pending={};series=[];skips=Counter();counts=Counter();uncovered=0
    with gzip.open(t.witness,'rb')as f:
        old=json.loads(next(f))
        for j,line in enumerate(f):
            new=json.loads(line)
            must(old['frame']==j and new['frame']==j+1,'boundary')
            delta=float(new['damage']-old['damage'])
            group=groups.get(j,[])
            if not group:
                if delta:uncovered+=1
                old=new;continue
            result=one(j,old,new,delta,group)
            old=new
            if isinstance(result,str):
                skips[result]+=1;continue
            for field in ('eligible','positive_gap','counter_equals_draw','counter_equals_contact','matches_capped','deaths'):
                counts[field]+=int(result[field])
            series.append(result)
    return dict(frames=t.num,eligible=counts,exclusions=skips,events_on_final_tick=len(groups.get(t.num-1,[])),
           no_callback_nonzero_total_change=uncovered,measurements=series)
def one(j,old,new,delta,group):
    seen=[w for w in group if w['phase']=='contact'];after=[w for w in group if w['phase']=='after']
    if not seen:return 'no_contact'
    if [w['phase']for w in group]!=['draw_begin','draw_end','contact','after']*len(seen):return 'association'
    keys=[int(w['receiver'])for w in seen]
    if not keys or len(set(keys))!=len(keys)or keys!=[int(w['receiver'])for w in after]:return 'duplicate_or_unaligned'
    # The legacy column "accepted" is the raw boolean returned by Health.
    # Do not infer damage acceptance from its label. Check actual HP instead.
    flags=[int(w['rawResult'])for w in after]
    if any(int(w['critical'])for w in after+seen):return 'critical'
    if any(k not in old['enemyIds'] for k in keys):return 'not_previously_visible_opponent'
    before=[old['enemies'][old['enemyIds'].index(k)*13+4]for k in keys]
    later=[new['enemies'][new['enemyIds'].index(k)*13+4]if k in new['enemyIds']else None for k in keys]
    applied=[float(w['value'])for w in after]
    if any(q<=0 for q in applied):return 'zero_or_negative'
    raw=[float(w['value'])for w in group if w['phase']=='draw_end']
    killed=new['kills']-old['kills']
    removed=later.count(None)
    if removed!=killed:return 'unresolved_disappearance'
    # A missing enemy is inferred dead only for a matching kill count and
    # a confirmed receiver result at least equal to its previous HP.
    if any(v is None and amount+1e-5<hp for hp,v,amount in zip(before,later,applied)):return 'unattributed_kill'
    reductions=[a-(b if b is not None else 0.)for a,b in zip(before,later)]
    if not all(math.isclose(a,b,abs_tol=1e-5)for a,b in zip(reductions,applied)):return 'other_health_change'
    return dict(tick=j,return_flags=flags,eligible=True,targets=len(keys),pre=before,post=later,receiver=applied,draw=raw,change=delta,deaths=killed,
            inferred_from_disappearance=removed,positive_gap=delta>sum(applied)+1e-5,
            counter_equals_draw=math.isclose(delta,sum(raw),abs_tol=1e-5),counter_equals_contact=math.isclose(delta,sum(applied),abs_tol=1e-5),
            matches_capped=all(math.isclose(min(x,y),v,abs_tol=1e-5)for x,y,v in zip(raw,before,applied)))
def run(protocol,label):
    e=envroot('SKUL_EVIDENCE');spec=read(e/'work'/(slug(protocol)+'.json'))
    combined=Counter();exclusion=Counter();cases={};allrows=[]
    for job in spec['jobs']:
        t=Trace(e/'实验'/job[0]/'slot01')
        must(t.spec['options']['extra'].get('LAB_JSON')=='1'and proof(t.slot)['complete'],'probes')
        if '--tape'in job:tapetest(t,e/'实验'/job[job.index('--tape')+1][6:])
        v=stats(t);cases[job[0]]=v;combined.update(v['eligible']);exclusion.update(v['exclusions']);allrows.extend(v['measurements'])
    parts={}
    for name,group in [('all',allrows),('outside_discovery_tick',[v for v in allrows if v['tick']!=419]),('fully_visible_post',[v for v in allrows if not v['deaths']]),('kill',[v for v in allrows if v['deaths']])]:
        parts[name]=dict(events=len(group),kills=sum(v['deaths']for v in group),gap=sum(v['positive_gap']for v in group),
            raw_agree=sum(v['counter_equals_draw']for v in group),effect_agree=sum(v['counter_equals_contact']for v in group),
            capped=sum(v['matches_capped']for v in group),reported=sum(v['change']for v in group),
            confirmed=sum(sum(v['receiver'])for v in group))
    art=e/'核验'/slug(label);art.mkdir()
    save(art/'hit_cost.json',dict(summary=parts,counts=combined,skipped=exclusion,cases=cases,source=sha(e/'work'/(protocol+'.json')),code=sha(Path(__file__))))
    print('PASS attributed damage',len(cases),dict(combined),dict(exclusion))
    print(parts)
if __name__=='__main__':run(*sys.argv[1:3])
