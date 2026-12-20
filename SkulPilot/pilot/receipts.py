"""Recover actual decisions from input requests and subsequent observations, including failures."""
from __future__ import annotations
import argparse,bisect,csv,gzip,json,sys,collections
from pathlib import Path
def observe(directory):
    trace=directory/'states.jsonl.gz'
    opener=gzip.open
    if not trace.exists():trace=directory/'states.jsonl';opener=open
    with opener(trace,'rb') as src:
        for line in src:
            if line.endswith(b'\n'):yield json.loads(line)
    latest=directory/'latest.json'
    if latest.is_file():yield json.loads(latest.read_bytes())
def decisions(directory):
    path=directory/'decisions.jsonl'
    if not path.exists():return []
    decisions=[]
    for line in path.read_bytes().splitlines():
        try:d=json.loads(line)
        except ValueError:continue
        if d['chosen'].startswith('act '):decisions.append(d)
    return decisions
def format_item(s):
    if not s:return ''
    return str(s)[:80]
def matched(before,req,after,bid):
    word,_,name=req.partition(' ')
    tag=bid.get('offer','')
    price=bid.get('price',0)
    value=after.get('gold',0);start=before.get('gold',0)
    delta=start-value
    if word in ('Chest','HardmodeChest','BossChest','Grave','DeterminedGrave','TreasureChest'):
        if any(bool(o) and a==0 for o,a in zip(after.get('stock') or [],after.get('prices') or []) if o.startswith(('Weapon|','Item|','Quintessence|'))):return True
        return False
    if word in ('AdventurerGearReward','GoldReward'):return after['gold']>start
    if word=='ability':return 'Upgrade' in (after.get('dialogueName') or '')
    if word=='food':
        return price>0 and delta==price and after['hp']>before['hp']+.4
    if word=='glyph':
        return (not price or delta==price or before['quartz']-after['darkQuartz']==price) and (
            any((q or '').startswith('Inscription|'+name+'|') for q in after['stock'] or []) or
            any(q.startswith(name+'|') and int(q.split('|')[2])>0 for q in after.get('inscriptions') or []))
    if word=='service':
        if name=='fragments':return after['bones']>before['bones']
        if name=='meal':return after['hp']>before['hp']+.5
        if name=='duplicate':
            return any(v>=2 and v>collections.Counter(before.get('items') or [])[k] for k,v in collections.Counter(after.get('items') or []).items())
        if name in ('PurchasedMaxHealth','LifeChange'):
            return after['maxHp']>before['maxHp'] and (price==0 or delta==price)
        if name=='PurchasedShield':
            return after.get('shield',0)>before.get('shield',0) and 'shield' in before and (not price or delta==price)
        return None
    if word in ('altar','return','continue'):
        if word=='altar':return after.get('wins',0)>before.get('wins',after.get('wins',0)) if 'wins' in before else None
        if word=='return':return after.get('outcome')=='victory'
        return after['chapter']=='HardmodeChapter6'
    if word=='unlock':
        return any(k.split('|')[-1]==name for k in (after.get('unlocked') or [])) and price>0 and before['quartz']-after['darkQuartz']==price
    if word=='awaken':
        return after['bones']<before['bones'] and after['skull']!=before['skull']
    if word=='bone':return after['bones']<before['bones']
    if word=='bones':return after['bones']>before['bones']
    if word=='refresh':return delta==price and price>0
    if word=='potion':return after['hp']>before['hp']
    if word=='Item':return collections.Counter(after['items'] or [])[name]>collections.Counter(before['items'] or [])[name] and (price==0 or delta==price)
    if word=='Weapon':return name in (after['skull'],after['nextSkull']) and name not in (before['skull'],before['backup'])
    if word in ('Quintessence','Essence'):return name==after['essence'] and (not price or delta==price)
    if word=='dark':
        key=name.removeprefix('power ')
        def level(s):return max((int(q.split('/')[1]) for q in s.get('upgrades') or [] if q.split('/')[0]==key),default=0)
        if 'hearts' not in before:return level(after)>0
        return level(after)>level(before) and before['hearts']-after.get('quartz',0)==price
    if word=='salvage':return after['gold']>start or after['maxHp']>before['maxHp']
    if word in ('gate','story'):return after['room']>before['room']
    return None
def examine(directory):
    requests=decisions(directory)
    if not requests:return []
    times=[r['frame'] for r in requests]
    out=[];records=[]
    for r in requests:
        req=r['chosen'][4:]
        bid=next((v for v in r.get('bids',[]) if v['action']==req),{})
        row=dict(run=directory.name,frame=r['frame'],room=r['room'],request=req,price=bid.get('price'),currency=bid.get('currency'),
            reason=bid.get('reason'),evidence=bid.get('extra'),gold=r['gold'],hp=round(r['hp'],1),bones=r['bones'],dark_quartz=r['quartz'],
            confirmed='',after_frame='',after_gold='',after_hp='',after_bones='',after_dq='',incoming='',outgoing='')
        records.append((r,req,bid,row))
    for s in observe(directory):
        t=s['frame']
        j=bisect.bisect_left(times,t)-1
        if j<0:continue
        r,req,bid,row=records[j]
        if row['confirmed']=='yes' or t-r['frame']>(5200 if req.startswith(('story','gate','return','continue','altar')) else 560):continue
        ok=matched(r,req,s,bid)
        if ok is None:row['confirmed']='unscored'
        elif ok:
            old=collections.Counter(r.get('items') or []);new=collections.Counter(s.get('items') or [])
            row.update(confirmed='yes',after_frame=t,after_gold=s['gold'],after_hp=round(s['hp'],1),after_bones=s['bones'],after_dq=s['darkQuartz'],
                       incoming='|'.join((new-old).elements()),outgoing='|'.join((old-new).elements()))
        else:row['confirmed']='unconfirmed'
    return [r[-1] for r in records]
def main():
    pa=argparse.ArgumentParser()
    pa.add_argument('directory',type=Path);pa.add_argument('--out',type=Path)
    a=pa.parse_args()
    rows=examine(a.directory)
    if not rows:print('No decisions');return
    dest=a.out or a.directory/'receipts.csv'
    with dest.open('w',encoding='utf-8-sig',newline='') as stream:
        w=csv.DictWriter(stream,fieldnames=rows[0].keys());w.writeheader();w.writerows(rows)
    print(len(rows),dict(collections.Counter(x['confirmed'] for x in rows)))
if __name__=='__main__':main()
