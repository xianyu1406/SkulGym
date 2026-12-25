"""Link the discovery experiment to independent, already allocated opening conditions.
Report both arrival and the identity of the first observed replacement, not just a median FPS.
"""
from engine_run import *
from collections import defaultdict,Counter
from time_review import Trace
import numpy as np

def natural_gear(changes):
    start=changes[0][1] if changes else None
    return next(([j,k]for j,k,_,_ in changes if k and k!=start),None)

def summary(rows):
    elapsed=sum(q['seconds']for q in rows);n=sum(q['inputs']for q in rows)
    return dict(launches=len(rows),seconds=elapsed,inputs=n,inputs_per_second=n/elapsed,
        approx_ready_enemy_hz=sum(q['fight']for q in rows)/elapsed,observed_enemy_hz=sum(q['enemy']for q in rows)/elapsed,
        room3=sum(q['room3']is not None for q in rows),first_enemy=sum(q['enemy']>0 for q in rows),
        gear_opportunities=sum(q['gear_expected']for q in rows),
        gear_exact=sum(q['gear_match']and q['gear_expected']for q in rows),gear_changed=sum(q['gear']is not None for q in rows),
        use=sum(q['use']for q in rows),held_target=sum(q['available']for q in rows),
        direct_wait=sum(q['extra']for q in rows),unqualified=sum(q['warning']for q in rows),
        outcome=Counter(q['end']for q in rows))

def summarize(discovery,test,out):
    root=envroot('SKUL_EVIDENCE');records=[];verification={};pairs=defaultdict(list);conditions={}
    for key in (discovery,test):
        p=root/'核验'/slug(key)/'polls.json';q=read(p)
        plan=root/'work'/(key+'.json');spec=read(plan)
        must(sha(plan)==q['input'],'sealed treatment')
        verification[key]=sha(p)
        for name,x in q['cases'].items():
            case=x['case'];conditions.setdefault(case,[]).append(x)
        for pair in q['comparisons']:
            roles='/'.join(sorted(pair['roles']))
            pairs[roles].append(dict(case=pair['case'],initial_rng=pair['same_opening_rng'],endpoint=pair['same_end'],
                        first_position=pair['groups']['position']['first'],first_time=pair['groups']['scaled']['first'],
                        first_step=pair['groups']['physics']['first'],lengths=pair['extent']))
    for case,items in conditions.items():
        must(Counter(s['settings']for s in items)=={'reference':2,'map':2,'required':2},'three arms')
        desired=[natural_gear(s['equipment'])for s in items if s['settings']=='reference']
        for x in items:
            h=root/'实验'/x['name']/'slot01';t=Trace(h)
            must(sha(h/'meter-000.f64')==x['states'],'meter digest')
            first=natural_gear(x['equipment'])
            ok=(len(desired)==2 and desired[0]==desired[1]and bool(desired[0]))
            live=(t('enemy')>0)&(t('hp')>0)&(t('blockedPrompt')==0)&(t('dialoguePrompt')==0)&(t('hasMap')>0)
            records.append(dict(source=x['name'],case=case,discovery=x['name'].startswith(discovery+'_'),
               method=x['settings'],gear_expected=ok,gear_match=bool(ok and first==desired[0]),gear=first,
               reference_first=desired,inputs=t.num,room3=x['first_room3'],enemy=int(np.sum(t('enemy')>0)),
               fight=int(live.sum()),seconds=x['elapsed'],extra=x['exclusive_added_wait'],use=len(x['controls']),
               available=sum(v['available']for v in x['controls']),warning=bool(x['unconfirmed']or x['reserve_warnings']),end=x['terminal']))
    totals={};failed={r['case']for r in records if r['warning']}
    for dataset,choose in [('discovery',lambda v:v['discovery']),('recheck',lambda v:not v['discovery']),
                           ('no_flagged_blocks',lambda v:v['case']not in failed),('overall',lambda v:True)]:
        totals[dataset]={}
        for arm in ['reference','map','required']:
            group=[v for v in records if choose(v)and v['method']==arm]
            if not group:continue
            z=summary(group);totals[dataset][arm]=z
            print(dataset,arm,z['launches'],z['gear_exact'],z['gear_opportunities'],z['room3'],round(z['inputs_per_second'],1),round(z['observed_enemy_hz'],1))
    save(root/'核验'/(slug(out)+'.json'),dict(verified=verification,code=sha(Path(__file__)),observations=records,summary=totals,
         contrasts=pairs,quarantine=sorted(failed),scope='First replacement and index must agree across both pacing controls before being counted as comparable. The auxiliary approx_ready_enemy_hz field is a rough post-hoc control proxy. It is not the stricter pre-action ledger combat measure.'))
if __name__=='__main__':summarize(*sys.argv[1:4])
