"""Prospective same-width replication check. Retain original and paired follow-ups."""
from statistics import geometric_mean
KEYS=('controls_hz','exposed','cold','cpu10k','mean_lane_p99')
def effect(high,low):
    if low['width']!=2 or high['width']!=3 or any(t[k]<=0 for k in KEYS for t in (high,low)):
        raise ValueError('width or denominator')
    return {k:high[k]/low[k]for k in KEYS}
def policy(p):
    return p['controls_hz']>1.03 and p['exposed']>=.95 and max(p['cpu10k'],p['mean_lane_p99'])<=1.25
def average(rows):
    return {k:geometric_mean(t[k]for t in rows)for k in KEYS}
def qualify(baseline,first,left,center,right):
    if len({r['case']for r in (baseline,first,left,center,right)})!=1:raise ValueError('context')
    old=effect(first['summary'],baseline['summary'])
    a=effect(left['summary'],center['summary'])
    b=effect(right['summary'],center['summary'])
    all_results=average([old,a,b]);additional=average([a,b])
    checks=dict(technical=all(r['qualified']and r['summary']['all_confirmed']and not r['summary']['pressure']
             for r in (baseline,first,left,center,right)),new_pair=right['advance']and policy(b),
             followup=policy(additional),inclusive=policy(all_results))
    return dict(original=old,preceding=a,following=b,additional=additional,combined=all_results,
                checks=checks,eligible=all(checks.values()))
