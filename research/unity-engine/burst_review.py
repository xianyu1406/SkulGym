"""Replay one admission event and count the retrospective cost of extra margin.
No retrospective policy can establish a counterfactual safe run.
"""
from engine_run import *
from early_warning import EarlyWarning
from collections import Counter
import statistics

def incident(h):
    safe=read(h/'safety.json');q=read(h/'preflight.json');raw=h/'resources.jsonl'
    must(safe['resources']==sha(raw)and safe['no_clients']and safe['original_binaries_unchanged']and safe['save_unchanged'],'protection')
    items=[json.loads(z)for z in raw.read_bytes().splitlines()];guard=Guard(**q['guard']);monitor=EarlyWarning()
    base=q['facts'];lines=[];high=0;first=None
    for i,t in enumerate(items):
        now=sum(x['private']for x in t['processes'].values());high=max(high,now)
        actual=monitor.sample(t['at'],t,guard)
        if first is None and t['early']:first=i
        loss=base['available']-t['available']
        lines.append(dict(index=i,after_s=t['at']-items[0]['at'],available=t['available'],ram=t['free'],commit_change=loss,
             private=now,residual_mib=loss-now,early=t['early'],retrospective=actual,pressure=t['pressure']))
    return dict(safety=sha(h/'safety.json'),raw=sha(raw),starting=base['available'],series=lines,peak_private=high,
        maximum_commit_drop=max(z['commit_change']for z in lines),maximum_residual=max(z['residual_mib']for z in lines),
        minimum=min(z['available']for z in lines),first_warning=first,exit=read(h/'slot01/exit.json'),
        phases=sorted({x['phase']for t in items for x in t['processes'].values()}),
        early_replay_disagreement=sum(z['early']!=z['retrospective']for z in lines))
def sensitivity(items,signals,additional):
    rows=[z for z in items if z['rules'][:4]==[2048,6144,4352,12288]and z['request']==1]
    keep={z['tag']for z in rows if not z['reasons']['1']and z['snapshot']['available']>=6400+additional}
    omitted={z['tag']for z in rows if z['tag']not in keep}
    return dict(extra=additional,snapshots=len(rows),would_start=len(keep),deferred=len(omitted),
           prior_reserve_alerts_deferred=sorted(omitted&signals),prior_reserve_alerts_still_eligible=sorted(keep&signals))
def review(cut,interruption,out):
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(cut)+'.json');s=read(f);trial=e/'实验'/slug(interruption)
    scope=incident(trial)
    before=[q for q in s['preflights']if q['tag'].startswith('ready_')and q['tag']!=interruption]
    records={q['tag']:incident(e/'实验'/q['tag'])for q in before}
    samples={name:[x[name]for x in records.values()]for name in ('peak_private','maximum_commit_drop','maximum_residual')}
    distribution={k:dict(n=len(q),minimum=min(q),median=statistics.median(q),p95=statistics.quantiles(q,n=100,method='inclusive')[94],maximum=max(q))
                  for k,q in samples.items()}
    scores=[sensitivity(s['preflights'],set(s['quarantines']),margin)for margin in [0,512,1024,1408,1792]]
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(f),script=sha(Path(__file__)),interruption=scope,review=scores,comparable=distribution,
         preceding_files={k:v['raw']for k,v in records.items()},
         boundary='The residual includes shared allocations, the rest of the system, rounding and scheduling. This is a retrospective eligibility curve, not evidence that any deferred run would subsequently succeed. No protection threshold was modified.'))
    print('BURST',scope['starting'],scope['minimum'],scope['peak_private'],scope['maximum_residual'],distribution)
    print('COST',[(q['extra'],q['would_start'],len(q['prior_reserve_alerts_deferred']))for q in scores])
if __name__=='__main__':review(*sys.argv[1:4])
