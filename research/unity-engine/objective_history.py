"""Reconcile current-play hidden boss events, lasting gains and remaining objectives."""
from __future__ import annotations
from pathlib import Path
import hashlib,sys,json
from campaign_ledger import evaluate,check
def conclusion(x):
    n=x['n'];goal=x['requested'];won=x['status']=='victory'
    a=x['dark_tick'];b=x['king_tick']
    check(type(n)is int and n>0 and type(a)is int and type(b)is int and
          all(v<=n for v in (a,b))and all(type(x[k])is bool for k in ('recorded_king','goal','dark','king','encounter')),'event types')
    d=(0<a<=n and x['difficulty']>=0 and x['recorded_dark']>=x['difficulty'])
    k=0<b<=n and x['recorded_king']
    labels={'mirror':won,'dark':d and not k and x['status']=='dark_cleared','emperor':k and won and not d,
        'secret':d and k and a<b and won}
    check(x['dark']==d and x['king']==k and x['encounter']==labels[goal],'chronology')
    check(x['goal']==(len(x['remaining'])==0)and x['missing']>=0 and
       (('equipment'in x['remaining'])==(x['missing']>0))and
       (('rescue'in x['remaining'])==(x['waiting']>0)),'separate goals')
    return dict(dark_this_run=d,king_this_run=k,confirmed=labels[goal],status=x['status'],met=x['goal'],
         unresolved=x['remaining'],missing_items=x['missing'],waiting_allies=x['waiting'])
def compute(doc,trials):
    evaluate(trials)
    check(doc['schema']=='campaign-proof/v1','protocol')
    cases={};matched=set();ahead=doc['proof']
    for chain in trials['campaigns']:
        label=chain['start'];cases[label]=[]
        for r in chain['attempts']:
            token=r['source'];x=ahead[token];check(token not in matched,'duplicate')
            check((r['controller_frames'],r['ending'],r['terminal'],r['planned'],r['success'])==
              (x['n'],x['requested'],x['status'],x['difficulty'],x['goal']),'links')
            matched.add(token);cases[label].append(conclusion(x))
    check(set(ahead)==matched,'unlisted trial')
    return cases
def reduce(trials,folders):
    doc=dict(schema='campaign-proof/v1',proof={},scope='Game credit requires an event on the measured timeline. Long-term goal satisfaction is independently checked after reopening. For an existing save this need not be the first historical victory.')
    for chain in trials['campaigns']:
        directory=folders[chain['start']]
        report=json.loads((directory/'report.json').read_bytes())
        for key,run in zip(chain['attempts'],report['runs'],strict=True):
            f=directory/('play-%04d'%key['ordinal'])/'episode.json'
            raw=f.read_bytes();token=hashlib.sha256(raw).hexdigest()
            check(token==key['source'],'manifest')
            v=json.loads(raw);s=v['end'];m=run['assessment'];p=run['encounter']
            check(run['verified']and v['encounter']==p and p['target']==run['ending']and p['status']==v['status'],'goal evidence')
            doc['proof'][token]=dict(n=s['frame'],requested=run['ending'],status=v['status'],difficulty=run['difficulty'],
                 recorded_dark=s.get('hiddenClear',-1),recorded_king=s.get('emperorCleared',False),
                 dark_tick=s.get('darkDefeatFrame',-1),king_tick=s.get('emperorDefeatFrame',-1),
                 goal=m['goal_met'],remaining=m['remaining'],waiting=m['unresolved_allies'].bit_count(),
                 missing=len(m['missing']),dark=p['dark'],king=p['emperor'],encounter=p['confirmed'])
    doc['summary']=compute(doc,trials)
    return doc
def verify(doc,trials):
    q=compute(doc,trials);check(q==doc['summary'],'recompute');return q
if __name__=='__main__':print(verify(*[json.loads(Path(k).read_bytes())for k in sys.argv[1:3]]))
