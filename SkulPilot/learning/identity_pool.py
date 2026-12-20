"""Calibrate drop mass at item level before distributing it over observed inscription rolls.

Use only audited development observations from the supplied lineage. Separate
merchant-only IDs so that a yet-to-be-unlocked offer is not a current competitor.
"""
from pathlib import Path
import json,math,sys,collections,hashlib,gzip,argparse,statistics
try:from orjson import loads
except ImportError:loads=json.loads

def counts(work,source):
    by_code=collections.defaultdict(collections.Counter)
    history=collections.Counter();locked=collections.defaultdict(set)
    for f in sorted((work/'training').glob('*.json')):
        old=loads(f.read_bytes())
        if 'builds' in old:history.update(old['displayed'])
    for i,(tag,trace) in enumerate(sorted(source.items())):
        folder=work/'runs'/tag
        meta=loads((folder/'result.json').read_bytes())
        assert meta['trace']==trace and meta['kind']=='dev' and meta['audited'] and not meta['practice']
        seed=meta['request']['seed'];seen=set()
        with gzip.open(folder/'states.jsonl.gz') as f:
            for raw in f:
                if b'Item|' not in raw:continue
                try:s=loads(raw)
                except ValueError:s=json.loads(raw)
                if not s.get('chapter') or not s['chapter'][-1].isdigit() or s['blocked'] or s['dialogue']:continue
                for j,offer in enumerate(s['stock'] or []):
                    if not offer.startswith('Item|'):continue
                    code=offer[5:]
                    fields=code.split('|')
                    if len(fields)!=4 or fields[-1] not in ('Common','Rare','Unique','Legendary'):continue
                    if s['currency'][j]=='DarkQuartz' and s['prices'][j]>0:
                        locked[fields[0]].add(code);continue
                    obj=s['objectIds'][j]
                    if obj in seen:continue
                    seen.add(obj);by_code[code][seed]+=1
        if i%20==19:print(i+1,'traces',len(by_code),len(locked),'seen',flush=True)
    return by_code,history,locked
def assign(by_code,history,locked):
    grouped=collections.defaultdict(list)
    for code in sorted(by_code):grouped[code.split('|')[0]].append(code)
    table=[];observed={};tier_mass=collections.defaultdict(list)
    def split(key,variants,base):
        mass=max(1,round(256*base))
        amounts=[sum(by_code.get(k,{}).values())+.5 for k in variants]
        cum=0;prior=0
        for code,n in zip(variants,amounts):
            cum+=n
            high=round(mass*cum/sum(amounts))
            if high>prior:table.append(str(high-prior)+'\t'+code)
            prior=high
        assert prior==mass
        observed[key]=dict(weight=mass,forms=len(variants),offers=int(sum(amounts)-.5*len(amounts)))
    for key,variants in grouped.items():
        c=collections.Counter()
        for code in variants:c.update(by_code[code])
        value=max(1,round(2*math.sqrt(sum(math.sqrt(v)for v in c.values())+min(36,history[key]))))
        tier_mass[variants[0].split('|')[-1]].append(value)
        split(key,variants,value)
    for key,variants in sorted(locked.items()):
        if key in grouped:continue
        grade=next(iter(variants)).split('|')[-1]
        split(key,sorted(variants),statistics.median(tier_mass[grade]))
    return table,observed
def validate(by_code,prior):
    grouped=collections.defaultdict(collections.Counter)
    for k,v in by_code.items():grouped[k.split('|')[0]].update(v)
    item_grade={k.split('|')[0]:k.split('|')[-1]for k in by_code}
    high=collections.Counter()
    for row in prior['offers']:
        mass,code=row.split('\t');high[code.split('|')[0]]+=int(mass)
    results=[]
    for grade in sorted(set(item_grade.values())):
        items=[k for k,g in item_grade.items()if g==grade]
        seen=[sum(grouped[k].values()) for k in items]
        z=sum(seen);base=sum(high[k]for k in items)
        for key,count in zip(items,seen):
            forms=sum(k.startswith(key+'|')for k in by_code)
            if forms>1:results.append(dict(item=key,tier=grade,relative_count=count/z,prior=high[key]/base,forms=forms))
    return results
def build(work,origin,dest):
    fit=loads((origin/'pool_fit.json').read_bytes())
    prior=loads((origin/'pool.json').read_bytes())
    raw,history,locked=counts(work,fit['real_source_runs'])
    assert set(raw)=={x.split('\t')[1] for x in prior['offers']}
    weights,details=assign(raw,history,locked)
    check=validate(raw,prior)
    for row in check:
        row['corrected']=details[row['item']]['weight']/sum(int(q.split('\t')[0]) for q in weights if q.endswith('|'+row['tier'])and q.split('\t')[1]in raw)
    dest.mkdir(exist_ok=True,parents=True)
    for file in sorted(origin.glob('*.json')):
        if file.name!='pool.json' and not file.stem.startswith('part'):continue
        doc=loads(file.read_bytes());doc.update(offers=weights,conditional=sorted(locked))
        (dest/file.name).write_text(json.dumps(doc,separators=(',',':'),allow_nan=False),encoding='utf8')
    fit.update(sha256=hashlib.sha256((dest/'pool.json').read_bytes()).hexdigest(),identity=details,locked=sorted(locked),
               adjustments=check,observed_items=len({q.split('|')[0] for q in raw}),conditional_items=len(locked))
    (dest/'pool_fit.json').write_text(json.dumps(fit,ensure_ascii=False,indent=1),encoding='utf8')
    print('adjusted',check,'conditional',len(locked),'rows',len(weights))
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('work',type=Path);p.add_argument('origin',type=Path);p.add_argument('dest',type=Path)
    q=p.parse_args();build(q.work,q.origin,q.dest)

