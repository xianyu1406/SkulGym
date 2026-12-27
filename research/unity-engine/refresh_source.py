"""Match four positive-price item offers to physical objects and terminal debit receipts.
Each session is an observation of the previous controller. The future is never used online.
"""
from pathlib import Path
import hashlib,re,json,sys
from store_funnel import receipt
from market_windows import digest,accounting,blocks,market
from refresh_value import require,classify,report

def key(x):
    return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()
def inventory(s):
    return {s['objectIds'][n]:(k,s['prices'][n])for n,k in enumerate(s['stock'])if k and k.startswith('Item|')
          and s['currency'][n]=='Gold'and s['prices'][n]>0}
def active(v):
    return v['chosen'].startswith('act ')
def enrich(row,view,dec,states,all_actions):
    now=row['frame'];before=states[now];old=inventory(before)
    live=all_actions[now];bid,=[b for b in row['bids']if b['action']=='refresh']
    require(bid['kind']=='CollectorReroll'and bid['price']>0 and bid['reason']=='value of new shelf','supported type')
    m=re.fullmatch(r'samples (\d+) / slots (\d+) / expected ([-.0-9]+) / cost ([-.0-9]+) / useful ([-.0-9]+)',bid['extra'])
    require(m and int(m[2])==4,'forecast')
    chapter=int(before['chapter'][-1]);stage=before['stage']
    nxt=states.get(now+1)
    amount=None if not nxt or nxt['room']!=row['room']else before['gold']-nxt['gold']
    # A cached distance-sorted index can change while walking. Verify the
    # stable engine identity against the current complete array instead.
    matches=[n for n,obj in enumerate(before['objectIds'])if obj==bid['id']]
    aligned=bool(live['aligned']and row['room']==before['room']and row['items']==before['items']and
            len(matches)==1 and bid['price']==before['prices'][matches[0]] and
            before['objectNames'][matches[0]].split('/')[0]=='CollectorReroll')
    proof=dict(next_delta=amount,issued=live['pressed'],same_frame=aligned,
               old_confirmation=receipt(live)=='effect',old_category=receipt(live))
    fresh=None;fingerprint=None;prices=None;names=None;other=[];after=0
    for nxt in dec:
        t=nxt['frame'];lag=t-now
        if lag<=0:continue
        if lag>240 or nxt['room']!=row['room']or not market(nxt):break
        real=states.get(t)
        if real is not None:
            goods=inventory(real)
            if len(goods)==4 and set(goods)!=set(old):
                rows=[(b['id'],b)for b in nxt['bids'] if b['price']>0 and b['currency']=='Gold'and b['offer'].startswith('Item|')]
                offers={q[0]:q[1]for q in rows}
                matches=len(offers)==len(rows)==4 and set(offers)==set(goods)and all((v['offer'],v['price'])==goods[i] and
                    real['objectIds'].count(i)==1 for i,v in rows)
                stale=sum(not (0<=v['index']<len(real['objectIds']) and real['objectIds'][v['index']]==i)for i,v in rows)
                same=bool(row['slots']==nxt['slots']and row['skull']==nxt['skull']and row['backup']==nxt['backup'] and
                   real['items']==nxt['items']==before['items']and real['gold']==nxt['gold']==row['gold']-bid['price']
                   and real['chapter']==before['chapter'] and real['stage']==stage and real['room']==row['room'] and
                   real['map']==before['map'])
                # In the installed evaluator, 'save funds' is assigned after
                # Kit.Gain when a positive marginal gain misses the spending cut.
                items=[dict(slot=real['objectIds'].index(i)if i in real['objectIds']else -1,price=q['price'],
                    gain=q['marginal'],evaluated=q['reason']in('equipment delta','save funds'),
                    gear=q['offer'].split('|')[1])for i,q in sorted(rows,key=lambda t:t[1]['offer'])]
                fresh=dict(unchanged=same,aligned=matches,lag=lag,items=items,index_drift=stale,
                    changed_ids=not(set(goods)&set(old)),listed_before=len(old))
                if matches and same and fresh['changed_ids']:
                    names=key(sorted(t[0]for t in goods.values()))
                    prices=key(sorted(goods.values()))
                    fingerprint=key([chapter,stage,row['slots'],row['skull'],row['backup'],row['gold'],row['foodReserve'],
                        bid['price'],sorted(old.values()),sorted(goods.values())])
                    break
        if active(nxt):break
    # A purchase requires a later distinct confirmed paid item action in the
    # same visit, before another refresh. Positive utility is not required.
    for later in view['actions']:
        if later['tick']<=now:continue
        if later['kind']=='refresh':break
        if later['kind']=='Item'and receipt(later)=='effect':other.append(later['tick'])
    observed=next((d for d in dec if d['frame']in other),None)
    if observed:
        name=observed['chosen'].removeprefix('act Item ')
        after=observed['frame']-now
        require(after>0 and active(observed),'sale')
        if prices:require(name in [b['gear']for b in fresh['items']],'another shelf')
    r=dict(tick=now,chapter=chapter,stage=stage,room=row['room'],price=bid['price'],gold=row['gold'],reserved=row['foodReserve'],
       proof=proof,expected=float(m[3]),fee=float(m[4]),probability=float(m[5]),reference_support=int(m[1]),post=fresh,
       purchased=bool(observed),purchase_delay=after or None,fingerprint=fingerprint,shelf_only=prices,composition=names)
    r['assessment']=classify(r)
    return r
def collect(folder):
    ledger=accounting(folder);orders=[json.loads(s)for s in (folder/'decisions.jsonl').read_text('utf-8-sig').splitlines()]
    require(not ledger['unlocated'],'same shop')
    monitored=[];seen=set()
    swap=[r for r in orders if active(r)and market(r)and r['chosen']=='act refresh']
    for chunk,view in zip(blocks(folder/'states.jsonl.gz'),ledger['blocks'],strict=True):
        states={x['frame']:x for x in chunk}
        require(len(states)==len(chunk)and view['min_tick']==min(states),'market clock')
        actions={w['tick']:w for w in view['actions']};require(len(actions)==len(view['actions']),'split actions')
        for r in swap:
            f=r['frame']
            if f not in actions:continue
            require(f not in seen and f in states and actions[f]['kind']=='refresh','unique frame')
            seen.add(f);monitored.append(enrich(r,view,orders,states,actions))
    require(len(monitored)==len(swap),'coverage')
    return dict(trace=ledger['source']['sample'],basis=ledger['source'],visits=len(ledger['blocks']),
        baseline=ledger['summary']['totals'],offers=monitored)
def payload(paths,protocol):
    sessions=[collect(Path(x))for x in paths]
    root=Path(__file__).resolve().parent
    return dict(schema='paid-shelf-observation/v1',protocol=digest(Path(protocol)),sessions=sessions,summary=report(sessions),
        program={k:digest(root/k)for k in ('refresh_value.py','refresh_source.py','store_funnel.py','market_windows.py')},
        scope='Overlapping engineering runs. Estimated probability concerns estimated gear margin, not a purchase or a win. Only complete visible positive-price inventory opportunities included. No assertion about unbought alternatives.')
if __name__=='__main__':
    data=payload(sys.argv[3:],sys.argv[2])
    with Path(sys.argv[1]).open('x',encoding='utf8')as f:json.dump(data,f,ensure_ascii=False,indent=1,allow_nan=False)
    print(data['summary'])
