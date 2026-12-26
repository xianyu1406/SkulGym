"""Independent count of mechanical dash readiness and follow-up during contact windows."""
from collections import Counter
from pathlib import Path
import json,math,hashlib,sys

def check(ok,key):
    if not ok:raise ValueError(key)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def account(trial):
    c=Counter();seen=set()
    for actor in trial['rows']:
        name=actor['case'];check(name not in seen,'duplicate');seen.add(name)
        check(actor['controls']>0 and actor['presses']>=len(actor['unchanged']),'denominator')
        c['presses']+=actor['presses'];c['controls']+=actor['controls']
        for p in actor['unchanged']:
            check(p['at']+1<actor['controls'] and p['ready'] and p['cooldown']>=0,'follow-up')
            c['no_new_edge']+=1
            if p['in_progress']:c['already_evading']+=1
            if p['cooldown']>0:c['cooldown_began']+=1
        for w in actor['forecasts']:
            origin=w['start'];aim=w['aim'];hit=w['next']
            sample=w['sample'];left=max(aim-9,origin);right=min(aim-4,w['through'],hit-1 if hit is not None else aim)
            check([r['t'] for r in sample]==list(range(left,right+1)),'coverage')
            check(4<=aim-origin<=90 and w['through']>=origin and (hit is None or origin<hit<=w['through']),'bounds')
            c['issued']+=1
            if hit is None and w['through']<aim+2:continue
            c['known']+=1
            positive=hit is not None and abs(aim-hit)<=2 and w['debit']>0
            if hit is not None and abs(aim-hit)<=2:c['hit']+=1
            if positive:c['positive']+=1;c['damage']+=w['debit']
            ready=spent=False
            for r in sample:
                check(r['cooldown']>=0 and math.isfinite(r['cooldown']),'cooldown')
                if not r['active']:continue
                ready|=r['learned'] and r['unlocked'] and not (r['protected']or r['evading'])
                spent|=r['defensive']
            check(ready==w['declared_available'],'ready')
            if ready:
                c['available']+=1
                if not spent:c['unspent']+=1
                if not spent and positive:c['unspent_paid']+=1
            if positive and sample and all(not r['unlocked']and r['cooldown']>0 for r in sample):
                c['cooldown_entire']+=1
    return dict(sorted(c.items()))
def make(root,key):
    import numpy as np
    from actor_review import load_actor
    from impact_trial import FIELDS,capture
    from contact_intervals import series
    study=root/'核验'/(key+'_timing.json');summary=read(study)
    launch=root/'work'/(key+'.json')
    check(summary['accepted']and digest(launch)==summary['protocol'],'study')
    rows=[]
    for old,source in zip(summary['samples'],read(launch)['allocation'],strict=True):
        here=root/'实验'/source['label']/'slot01'
        check(source['case']==old['case'] and old['id']==digest(here/'options.bin'),'origin')
        path=root/'work'/(key+'-receipts')/(source['label']+'.verified.json')
        check(old['receipt']==digest(path)and all(digest(here/k)==v for k,v in read(path)['measurement'].items()),'telemetry')
        meter=load_actor(here)[0];events,joined=capture(here,meter)
        check(joined==old['joined'],'contact')
        val=np.fromfile(here/'options.bin',dtype=np.dtype([(k,'<i4'if j<4 else'<f4')for j,k in enumerate(FIELDS)]))
        def state(t):
            f=int(val['flags'][t]);k=int(val['action'][t])
            check(int(val['tick'][t])==t and int(meter['held'][t])==k and int(meter['sampled'][t])==262143,'sample')
            return dict(t=int(t),cooldown=float(val['dashCd'][t]),learned=bool(f&2),unlocked=bool(f&1),evading=bool(f&8),
               protected=bool(f&4),active=bool(f&4096 and not f&(64|128|2048)and meter['scale'][t]>0),defensive=bool(k&544))
        presses=0;unchanged=[]
        for j in np.flatnonzero(meter['pressed'][:-1].astype('<i4')&32):
            t=int(j);r=state(t);s=state(t+1);presses+=1
            if r['evading']or not s['evading']:
                unchanged.append(dict(at=t,ready=r['unlocked']and r['learned'],in_progress=r['evading'],cooldown=s['cooldown']))
        preds=[(i,f['stable_mean'],at,q,end)for i,f,at,q,end in series(events)if f.get('stable_mean')is not None]
        windows=[]
        for record,(i,aim,at,q,limit)in zip(old['results']['ledger'],preds,strict=True):
            low=max(i,aim-9);high=min(aim-4,limit,at-1 if at is not None else aim)
            check([i,aim,at]==[record[k]for k in ('issued','center','next_tick')],'anchor')
            windows.append(dict(start=i,aim=aim,next=at,debit=q if at is not None else 0,through=limit,
                 declared_available=bool(record['available']),sample=[state(t)for t in range(low,high+1)]))
        check(presses==old['presses_with_next']and presses-len(unchanged)==old['presses_with_response'],'edge')
        rows.append(dict(case=old['case'],controls=len(val),forecasts=windows,presses=presses,unchanged=unchanged))
    result=dict(schema='dash-readiness/audit-v1',observer=digest(study),method=digest(Path(__file__)),rows=rows)
    result['totals']=account(result)
    for k in ('issued','known','hit','positive','available','unspent','unspent_paid'):
        check(result['totals'].get(k,0)==summary['totals'].get(k,0),k)
    return result
if __name__=='__main__':
    for path in sys.argv[1:]:
        q=read(Path(path));check(q['schema']=='dash-readiness/audit-v1' and q['totals']==account(q),'report')
        print(q['totals'])
