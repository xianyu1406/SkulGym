"""Transparent scoring of newly observed, paid inventory. No purchase or game APIs."""
from collections import defaultdict
from pathlib import Path
import math,json,sys,statistics

def require(valid,why):
    if not valid:raise ValueError(why)
def unit_cost(chapter,stage,cash):
    require(type(chapter)is int and 1<=chapter<=5 and type(stage)is int and stage>=0 and type(cash)is int,'phase')
    if chapter>=5:return .00009
    scale=min(1.75,(390+350*chapter)/max(250,cash))
    return (.0012+.0158*scale)*(.78 if chapter>=4 else 1.)*(.48 if chapter>=4 and stage>=1 else 1.)
def classify(r):
    check=r['proof'];forecast=r['probability'];cash=r['gold']-r['reserved']-r['price']
    require(type(r['price'])is int and r['price']>0 and 0<=forecast<=1 and r['gold']>=r['price']and
         type(r['reserved'])is int and r['reserved']>=0 and cash>=0,'offer')
    if not(check['issued']and check['same_frame']and check['next_delta']==r['price']):
        return dict(status='payment_unresolved',positive=None,realized=None)
    if r.get('post')is None:return dict(status='state_unresolved',positive=None,realized=None)
    live=r['post'];items=live['items']
    if not(0<live['lag']<=240 and live['unchanged'] and live['changed_ids']and
           live['aligned']and len(items)==4 and len({q['slot']for q in items})==4 and all(q['slot']>=0 for q in items)):
        return dict(status='shelf_unresolved',positive=None,realized=None)
    cost=unit_cost(r['chapter'],r['stage'],cash)
    require(abs(cost*r['price']-r['fee'])<=.051,'rounding or different gold value')
    deltas=[]
    for q in items:
        require(type(q['price'])is int and q['price']>0 and math.isfinite(q['gain']),'actual price and gain')
        if q['price']>cash:continue
        if not q['evaluated']:
            return dict(status='value_unknown',positive=None,realized=None)
        deltas.append(q['gain']-4.-q['price']*cost)
    best=max([0.]+deltas)
    return dict(status='observed',positive=bool(best>0),realized=round(best,6),net=round(best-r['price']*cost,6),
                expected_net=round(r['expected']-r['fee'],6),affordable=len(deltas))
def outcomes(rows):
    known=[(r,classify(r))for r in rows];pos=[(r,x)for r,x in known if x['positive']is not None]
    paid=[r for r,x in known if x['status']!='payment_unresolved']
    present=sum(q['positive']for _,q in pos)
    amount=sum(r['price']for r in paid)
    counts=defaultdict(int)
    for _,v in known:counts[v['status']]+=1
    total=sum(r['probability']for r,x in pos)
    return dict(actions=len(rows),debit=len(paid),spent=amount,classification=dict(counts),fully_scored=len(pos),
       observed_positive=present,forecast_count=round(total,6),
       rounded_count_interval=[round(sum(max(0.,r['probability']-.005)for r,x in pos),5),
                               round(sum(min(1.,r['probability']+.005)for r,x in pos),5)],
       score=round(statistics.mean((r['probability']-int(t['positive']))**2 for r,t in pos),6)if pos else None,
       predicted_margin=round(sum(q['expected_net']for r,q in pos),4),displayed_margin=round(sum(q['net']for r,q in pos),4),
       purchases=sum(bool(r['purchased'])for r in paid),positive_followed=sum(bool(r['purchased'])and q['positive']for r,q in pos),
       nonpositive_followed=sum(bool(r['purchased'])and not q['positive']for r,q in pos),
       drifted_shelves=sum(bool(r['post'].get('index_drift'))for r,x in pos),
       stale_purchase=sum(bool(r['purchased'])and bool(r['post'].get('index_drift'))for r,x in pos),
       old_unconfirmed=sum(not r['proof']['old_confirmation']for r in paid),
       mismatches=sum(q['positive']is not None and bool(r['purchased'])!=q['positive']for r,q in known))
def report(sessions):
    separate=[];unique={};seen=set();draws={};compositions=set()
    for session in sessions:
        require(session['trace']not in seen,'same trace');seen.add(session['trace'])
        for row in session['offers']:
            value=classify(row)
            require(value==row['assessment'],'rejected recount')
            separate.append(row)
            if row.get('fingerprint'):
                unique.setdefault(row['fingerprint'],row)
                draws.setdefault(row['shelf_only'],row);compositions.add(row['composition'])
    return dict(all=outcomes(separate),with_fingerprint=sum(bool(r.get('fingerprint'))for r in separate),
       first_per_context=outcomes(list(unique.values())),unique_priced_shelves=len(draws),unique_item_sets=len(compositions))
if __name__=='__main__':
    for path in sys.argv[1:]:
        doc=json.loads(Path(path).read_bytes());require(doc['summary']==report(doc['sessions']),'result')
        print(doc['summary'])
