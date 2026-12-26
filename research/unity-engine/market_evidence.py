"""Join decision intent, pressed button, balance change and re-observed inventory on a native timeline."""
from __future__ import annotations
from pathlib import Path
import json,bisect,gzip,struct,sys,hashlib
from collections import Counter,defaultdict
from shelf_bound import bound,require

def digest(path):
    with path.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def event_observations(folder):
    files={k:digest(folder/k)for k in ['actions.bin','states.jsonl.gz','episode.json','decisions.jsonl','protection.json']}
    require(all(read(folder/'protection.json').values()),'native save guard')
    end=read(folder/'episode.json')
    with gzip.open(folder/'states.jsonl.gz','rt',encoding='utf-8-sig')as f:states=[json.loads(v)for v in f]
    actions=(folder/'actions.bin').read_bytes()
    frames=[x['frame']for x in states];num=end['end']['frame']
    require(len(actions)==4*num and frames[0]==0 and frames[-1]<num and all(b>a for a,b in zip(frames,frames[1:])),'time axis')
    decisions=[json.loads(v)for v in (folder/'decisions.jsonl').read_text('utf-8-sig').splitlines()]
    visible=defaultdict(list);rows=[];opportunities=Counter();acts=Counter()
    for t in decisions:
        if not t['chosen'].startswith(('act ','plan ')):continue
        action=t['chosen'].split(' ',1)[-1]
        committed=t['chosen'].startswith('act ')
        if committed:acts[action.split(' ',1)[0]]+=1
        for b in t['bids']:
            opportunities[b['kind']]+=1
        selection=[b for b in t['bids']if b['kind']=='CollectorReroll']
        require(len(selection)<=1,'two simultaneous refresh costs need separate evidence')
        if not selection:continue
        q=selection[0];i=t['frame'];mask=struct.unpack_from('<i',actions,i*4)[0]
        j=bisect.bisect_left(frames,i)
        evaluated=q['reason']=='value of new shelf'
        active=committed and action=='refresh'
        nonempty=sum(bool(z)for z in t['slots']or[])
        require(nonempty==len(t['items']or[]),'displayed inventory size')
        data=dict(room=t['room'],frame=i,issued=active,occupied=nonempty,gold=t['gold'],food=t['foodReserve'],
            mask=mask,price=q['price'],priority=q['value'],margin=q['marginal'],evaluated=evaluated,
            reason=q['reason'],comparison=q['extra']if evaluated else '',chosen=action.split(' ',1)[0],order='act'if committed else'plan')
        if active:
            require(j+1<len(states) and frames[j]==i,'missing payment observation')
            before=states[j];after=states[j+1]
            require(before['gold']==t['gold']and before['room']==t['room']and before['why']=='use refresh' and
                    after['room']==t['room'],'intent state')
            data.update(elapsed=frames[j+1]-i,after=after['gold'])
            prior=sorted(z for z in before['stock']if z.startswith('Item|'))
            changed=None
            for state in states[j+1:]:
                if state['room']!=before['room']:break
                if state['frame']-i>240:break
                current=sorted(z for z in state['stock']if z.startswith('Item|'))
                if len(current)==len(prior)>0 and prior!=current:
                    changed=state['frame']-i;break
            data['same_size_new_items_at']=changed
        rows.append(data)
    # Describe decision records and after-state, separate from causal claims.
    summary=bound(rows)
    final_shop=next((x['room']for x in reversed(rows)if x['issued']),None)
    if final_shop is not None:
        start=min(x['frame']for x in rows if x['room']==final_shop and x['issued'])
        later=[s for s in states if s['frame']>=start and s['room']==final_shop]
        later_acts=[x for x in decisions if x['room']==final_shop and x['frame']>start and x['chosen'].startswith('act Item ')]
        summary_extra=dict(last_refresh_room=final_shop,subsequent_purchase_intents=len(later_acts),
            changed_inventory_count=sum(a['items']!=b['items']for a,b in zip(later,later[1:])),samples=len(later))
    else:summary_extra=None
    return dict(source=files,controls=num,observations=rows,summary=summary,events=len(decisions),bid_counts=dict(opportunities),
                intent_counts=dict(acts),observed_after_first_refresh=summary_extra)

def export(dirs,dest,root):
    code={k:digest(root/'src'/k)for k in ('Market.cs','Valuation.cs','Shelf.cs')}
    data=[event_observations(f)for f in dirs]
    require(len({d['source']['actions.bin']for d in data})==len(data),'distinct control sequences')
    q=dict(schema='visible-stock/v1',code=code,method=digest(Path(__file__)),episodes=data,
        scope='Visible reroll bids only. The deterministic bound fixes every other term, including later-state variables. The list is not an independent sample of shop visits. Omitted offers, later player utility and future rolls are unknown.')
    with dest.open('x',encoding='utf8')as f:json.dump(q,f,ensure_ascii=False,indent=1,sort_keys=True,allow_nan=False)
    return q

if __name__=='__main__':
    x=export([Path(p)for p in sys.argv[3:]],Path(sys.argv[1]),Path(sys.argv[2]))
    for q in x['episodes']:print(q['summary']['classified'],q['summary']['paid'],q['observed_after_first_refresh'])
