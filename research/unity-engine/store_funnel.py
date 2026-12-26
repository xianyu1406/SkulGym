"""Portable opportunity accounting: observed, valued, selected, paid and changed.

Input already contains independent observations bounded by the next payment
intention or exit. No game code, unrevealed outcomes or hidden offer tables.
"""
from collections import Counter
from pathlib import Path
import json,math,sys
SCHEMA='visible-opportunities/v1'
def check(x,msg):
    if not x:raise ValueError(msg)
def tier(q):
    if q is None:return 'absent'
    check(q['cost']>=0 and math.isfinite(q['value'])and math.isfinite(q['net']),'price')
    if not q['scored']:return 'unpriced'
    if q['value']>0:return 'positive'
    return 'nonpositive_net'if q['net']<=0 else'below_acceptance'
def receipt(x):
    if x['matched']!=1:return 'ambiguous_selection'
    if not x['pressed']:return 'missing_interact'
    missing=x['kind']=='refresh'and x['quote']is not None and not x['currency']
    if x['cost']<=0:return 'zero_price'
    if not missing and x['currency']!='Gold':return 'other_or_unknown_currency'
    # A blank currency field on refresh is inconclusive. Require both
    # an immediate exact gold change and the subsequent new inventory.
    if missing and (x['debit_after']!=1 or x['effect_after']is None):return 'unknown_currency'
    if not x['aligned']:return 'unobserved_start'
    if x['debit_after']is None:return 'no_exact_debit'
    check(0<x['debit_after']<x['window'],'payment window')
    if x['effect_after']is None:return 'debit_only'
    check(x['debit_after']<=x['effect_after']<x['window'],'change window')
    return 'effect'
def visit(row):
    x=row['actions']
    check(row['ticks']>0 and row['samples']>=1 and row['min_tick']>=0,'observation')
    check(all(0<=w['tick']-row['min_tick']<row['ticks']and w['window']>=1 for w in x),'frame indices')
    check(all(a['tick']<=b['tick']for a,b in zip(x,x[1:])),'order')
    payments=Counter();outcomes=Counter();declined=Counter();alternatives=Counter();successful=[];charged=[]
    gates=[];positive=0;chosen_worse=0
    for i,w in enumerate(x):
        q=w['quote'];level=tier(q);s=receipt(w);kind=w['kind'];outcomes[s]+=1
        if s in ('effect','debit_only'):
            payments[kind]+=w['cost'];charged.append(i)
            if s=='effect':successful.append(i)
        if kind=='gate':gates.append(i)
        if level=='positive':
            positive+=1
            if kind!='refresh':
                declined[kind]+=1
                if w['matched']==1 and w['value']>q['value']:
                    alternatives[kind]+=1
                    if w['cost']>0 and i not in charged:chosen_worse+=1
        if kind=='refresh'and s in ('effect','debit_only'):check(q is not None and w['cost']==q['cost'],'price mismatch')
    g=x[gates[-1]]if gates else None
    goal=tier(g['quote']) if g else'no_gate'
    final_cash=g['cash']-g['reserve']-g['quote']['cost']if g and g['quote']else None
    refresh=[i for i in charged if x[i]['kind']=='refresh']
    later=lambda i:any(j>i and x[j]['kind']=='Item'for j in successful)
    bounds=refresh[1:]+[len(x)]
    changed=sum(any(i<j<end and x[j]['kind']=='Item'for j in successful) for i,end in zip(refresh,bounds))
    return dict(actions=len(x),gate_attempts=len(gates),last_gate=goal,wallet_after_refresh_at_gate=final_cash,
        positive=positive,preferred_to_refresh=dict(declined),higher_priority=dict(alternatives),
        higher_unverified_paid=chosen_worse,payments=dict(payments),receipts=dict(outcomes),
        paid_refreshes=len(refresh),confirmed_shelf=sum(i in successful for i in refresh),
        purchases_before_next_refresh=changed,same_visit_purchase=bool(refresh and later(refresh[0])),
        items_changed=sum(x[i]['kind']=='Item'for i in successful),wallet_quotes=row['wallet_quotes'],
        bone_seen=row['bone_samples']>0,priced_bone=row['bone_quotes']>0,issued_bone=sum(a['kind']=='bone'for a in x),
        changed_bone=sum(x[i]['kind']=='bone'for i in successful))
def merge(rows):
    arr=[visit(v)for v in rows]
    counts={k:sum(a[k]for a in arr)for k in ['actions','gate_attempts','positive','higher_unverified_paid','paid_refreshes',
      'confirmed_shelf','purchases_before_next_refresh','same_visit_purchase','items_changed','wallet_quotes',
      'bone_seen','priced_bone','issued_bone','changed_bone']}
    for name in ['preferred_to_refresh','higher_priority','payments','receipts']:
        merged=Counter()
        for a in arr:merged.update(a[name])
        counts[name]=dict(merged)
    counts['departures']=dict(Counter(a['last_gate']for a in arr));counts['visits']=len(arr)
    counts['shops_with_payment']=sum(v['paid_refreshes']>0 for v in arr)
    counts['recorded_active_room_ids']=sum(len(v['room_ids'])for v in rows)
    return dict(visits=arr,totals=counts)
def evaluate(x):
    check(x['schema']==SCHEMA and len({k['source']['actions']for k in x['attempts']})==len(x['attempts'])>0,'distinct runs')
    for a in x['attempts']:
        check(a['summary']==merge(a['blocks']),'recompute')
    return [a['summary']['totals']for a in x['attempts']]
if __name__=='__main__':
    for s in evaluate(json.loads(Path(sys.argv[1]).read_bytes())):print(s)
