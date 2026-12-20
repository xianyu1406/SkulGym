"""Estimate the price and offer distribution from actually observed shop shelves."""
from pathlib import Path
from collections import Counter,defaultdict
import statistics,argparse,json,re,hashlib,math
def snapshots(folder):
    plan=json.loads((folder/'result.json').read_text(encoding='utf8'))
    if plan['kind']!='dev' or plan['practice'] or plan['status'] not in ('death','victory','stalled') or plan.get('audited')!=True:return
    log=folder/'decisions.jsonl'
    if not log.exists():return
    by_room={}
    for line in (folder/'progress.jsonl').read_bytes().splitlines():
        q=json.loads(line)
        if not q.get('chapter') or not q['chapter'][-1].isdigit():continue
        by_room.setdefault(q['room'],int(q['chapter'][-1]))
    visited=set()
    for line in log.read_bytes().splitlines():
        e=json.loads(line)
        room=e['room']
        if room not in by_room or 'BlackMarket' not in e['map']:continue
        bids=e.get('bids') or []
        price=next((b['price'] for b in bids if b.get('kind')=='CollectorReroll'),None)
        items=[b for b in bids if b.get('kind')=='DroppedGear' and b.get('currency')=='Gold' and b['price']>0 and b.get('offer','').startswith('Item|')]
        if not price or len(items)<2:continue
        # Retain the first priced observation for this shelf.
        key=(room,price);h=tuple(sorted((q['id'],q['offer']) for q in items))
        if key in visited or h in visited:continue
        visited.update([key,h])
        yield plan['request']['seed'],by_room[room],price,[(b['offer'][5:],b['price']) for b in items],plan['trace']
def main():
    ap=argparse.ArgumentParser();ap.add_argument('runs',type=Path);ap.add_argument('out',type=Path)
    ap.add_argument('--exclude',nargs='*',default=[]);opt=ap.parse_args()
    q=defaultdict(lambda:defaultdict(list));observed=defaultdict(Counter);freq=Counter();traces={};seeds=set();sizes=Counter();n=0
    for folder in sorted(opt.runs.glob('*')):
        if not (folder/'result.json').is_file() or folder.name in opt.exclude:continue
        for seed,c,p,items,trace in snapshots(folder):
            n+=1;seeds.add(seed);traces[folder.name]=trace;sizes[len(items)]+=1
            for code,cost in items:
                key=code.split('|')[-1]
                q[key][c].append(cost)
                freq[code]+=1
                observed[c,seed][key]+=1
    # Square-root shrinkage to reduce the influence of repeated training seeds.
    reg=sorted(freq)
    bands=[]
    for key in ('Common','Rare','Unique','Legendary'):
        costs=[int(round(statistics.median(q[key][chapter]))) if q[key][chapter] else 0 for chapter in range(1,6)]
        bands.extend(costs)
    # A repeated seed receives diminishing weight. The rarity prior is conditioned
    # on the chapter, leaving unobserved price bands out of the feasible set.
    grades=('Common','Rare','Unique','Legendary')
    shares=[0.]*20
    # Shrink the total weight once per identity. Split it among the observed
    # rolls conditionally. Wide roll vocabularies cannot manufacture extra mass.
    identity=Counter()
    for code,nitems in freq.items():identity[code.partition('|')[0]]+=nitems
    weights=[round(freq[k]/math.sqrt(identity[k.partition('|')[0]]),7) for k in reg]
    for chapter in range(1,6):
        count=Counter()
        for (c,seed),obs in observed.items():
            if c!=chapter:continue
            for k,v in obs.items():count[k]+=v/math.sqrt(max(1,obs.total()/12))
        for k in grades:
            if bands[grades.index(k)*5+chapter-1]:count[k]+=.5
        for k in grades:
            shares[grades.index(k)*5+chapter-1]=round(count[k]/max(1,count.total()),6)
    # Estimate missing probability mass separately in each chapter. A shelf
    # repeated in the same seed contributes only one exposure to this estimate.
    unique=defaultdict(Counter);samples=defaultdict(list);extras=defaultdict(list)
    distinct=set()
    for run in sorted(traces):
        d=opt.runs/run
        meta=json.loads((d/'result.json').read_bytes())
        seed=meta['request']['seed']
        chapters={}
        for line in (d/'progress.jsonl').read_bytes().splitlines():
            s=json.loads(line);ch=s.get('chapter')
            if ch and ch[-1].isdigit() and 'BlackMarket' in (s.get('map') or ''):chapters[s['room']]=int(ch[-1])
        for raw in (d/'decisions.jsonl').read_bytes().splitlines():
            s=json.loads(raw);chapter=chapters.get(s['room'])
            if not chapter or not 1<=chapter<=5:continue
            goods=[b for b in s.get('bids') or [] if b.get('kind')=='DroppedGear' and b.get('currency')=='Gold' and b.get('offer','').startswith('Item|') and b.get('price',0)>0]
            if len(goods)!=4:continue
            hashable=seed,chapter,tuple(sorted(b['offer'].split('|')[1] for b in goods))
            if hashable in distinct:continue
            distinct.add(hashable)
            for b in goods:
                code=b['offer'][5:];unique[chapter][code.partition('|')[0]]+=1
                if 'itemStat' in b:extras[code].append(float(b['itemStat']))
                if len(s['items'])==9 and b['price']<=s['gold'] and b['reason'] not in ('insufficient','reserve food'):
                    samples[chapter].append(min(50,max(0,float(b.get('marginal',0))-4)))
    novel=[];more={}
    for chapter in range(1,6):
        observed=unique[chapter]
        mass=sum(n==1 for n in observed.values())/max(1,observed.total())
        value=samples[chapter];pos=[q for q in value if q>0]
        prob=(len(pos)+1)/(len(value)+10)
        expected=(sum(pos)+16)/(len(pos)+2)
        novel.extend([round(min(.5,mass),5),round(prob,5),round(expected,4)])
        more[str(chapter)]=dict(count=observed.total(),singletons=sum(v==1 for v in observed.values()),full=len(value),positive=len(pos))
    # Visible item stat components vary by build. Only use a conservative pooled
    # adjustment when predicting a yet-unseen shelf, never for the actual purchase.
    uplift=[round(.72*sum(extras[k])/(len(extras[k])+5),4) for k in reg]
    data=dict(version=3,items=reg,weights=weights,costs=bands,shares=shares,novel=novel,uplift=uplift)
    opt.out.mkdir(parents=True,exist_ok=True)
    (opt.out/'market.json').write_text(json.dumps(data,separators=(',',':')),encoding='utf8')
    counts={f'{k}/{c}':len(z) for k in q for c,z in q[k].items()}
    report=dict(novel=novel,exposure=more,shares=shares,traces=traces,shelves=n,distinct_seeds=sorted(seeds),sample_size_by_band=counts,visible_slots=sizes,unique=len(freq),unique_items=len(identity))
    (opt.out/'market_fit.json').write_text(json.dumps(report,indent=2),encoding='utf8')
    print(n,len(freq),sizes,bands)
if __name__=='__main__':main()
