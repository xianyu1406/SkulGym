"""Compare like-sized completed groups. Keep an interrupted group and an untouched suffix explicit."""
from engine_run import *
from rolling_lab import versions
from rolling_review import aggregate
from paired_margin import observations,distribution
from rolling_costs import verify_budget
from queue_export import collect
from queue_recovery import verify_assignment,closed_group,inspect_tail
from collections import Counter

def check_early(e,recovery):
    assignment=e/'work'/(slug(recovery)+'.json');s=read(assignment)
    verify_assignment(assignment,s)
    origin=e/'work'/(s['origin']+'.json');old=read(origin);ref=e/'核验'/(s['recovery_source']+'.json');summary=read(ref)
    for k,row in enumerate(summary['intact']):
        must(closed_group(origin,old,k)==row and not row['issues'],'first-order group')
    return assignment,s,origin,summary

def analysis(recovery,out,margin,whole=None):
    e=envroot('SKUL_EVIDENCE')
    p,s,first,early=check_early(e,recovery)
    earlier=s['recovery_seal'];proof=None
    if whole:
        full=e/'核验'/(slug(whole)+'.json');data=read(full);proof=sha(full)
        must(data['initial']==earlier and data['plan']==sha(p)and data['program']==s['program']and
              data['records'][:3]==early['intact']and data['interruption']==early['interruption'],'same interrupted series')
        must(inspect_tail(p,s)==data['tail']and [closed_group(p,s,k)for k in (4,5)]==data['records'][3:],'same subsequent workloads')
    else:
        paths=e/'work'/(recovery+'-receipts')
        must(not paths.exists(),'unexpected later work')
        items=early['intact'];lost=early['interruption']['active_before_exit']
        data=dict(phase='auto',program=s['program'],interruption=early['interruption'],records=items,tail=None,
            complete_first=aggregate(items,'auto'),totals=dict(valid_controls=sum(t['inputs']for t in items),
            valid_usable=sum(t['usable']for t in items),split_controls=lost['inputs'],split_usable=lost['eligible']))
    exact,split,decomposed=collect(data)
    clean=all(not row['issues']for row in data['records'])
    must(clean and len(data['records'])in (3,5),'paired estimators')
    admitted=observations(e,dict(records=data['records'],methods=versions(),phase='auto',qualified=clean))
    marks=distribution(admitted)
    m=e/'核验'/(slug(margin)+'.json')
    save(m,dict(source=proof,first=earlier,plan=sha(p),phase='auto',metrics=marks,clients=admitted,code=sha(Path(__file__)),
          scope='Only complete timing cohorts. The protected stop and any follow-up on the split group are accounted separately.'))
    cost=[];work=[]
    for pos,r in enumerate(data['records']):
        src=first if pos<3 else p
        v=verify_budget(src,r,'auto');cost.append(v)
        work.append({k:r[k]for k in ('tag','variant','wall','active','inputs','usable','usable_hz','controlled_hz','callback','physics','outcomes',
                    'observed_live','issues','events','resource','peak_private','game_seconds','start_median','cpu_10k','cpu_total_10k','p95','p99')})
    must(all(q['max_live']<=2 for q in cost),'no more than two active clients')
    count=Counter()
    for x in work:
        count.update(controls=x['inputs'],usable=x['usable'],calls=x['callback'],physics=x['physics'],native_errors=sum(x['events'].values()),deaths=x['outcomes'].get('death',0))
    q=e/'核验'/(slug(out)+'.json')
    save(q,dict(first=earlier,whole=proof,plan=sha(p),code=sha(Path(__file__)),margin=sha(m),timing=cost,observed=work,counts=count,
          factors=decomposed,split=split,interrupted=data['interruption'],remaining=data['tail'],first_order=data['complete_first'],
          matched=data.get('both_rounds'),scope='Only the first three settings share one intact order. Independent vs fully barriered additionally compared on the reverse order if complete. Units are warm-free host cohorts.'))
    print('SCHEDULE',decomposed['totals'],decomposed['first_order'],decomposed['two_orders'])
    print('COSTS',count,marks)
if __name__=='__main__':analysis(*sys.argv[1:5])
