"""Build a compact reference distribution of gear offers and builds, never from evaluation trials."""
from pathlib import Path
import random,json,gzip,collections,sys,hashlib
try:from orjson import loads
except ImportError:from json import loads
def samples(p):
    with gzip.open(p/'states.jsonl.gz','rb') as f:
        for row in f:yield loads(row)
def main():
    history,runs,models=map(Path,sys.argv[1:4])
    legacy=[];prior=collections.Counter()
    for path in sorted(history.glob('*.json')):
        data=json.loads(path.read_text(encoding='utf8'))
        if 'builds' not in data:continue
        prior.update(data['displayed'])
        legacy+=data['builds']
    observed={};counts=collections.Counter();pool=collections.defaultdict(set);bundles={};receipts={}
    for run in sys.argv[4:]:
        directory=runs/run
        plan=loads((directory/'result.json').read_bytes())
        assert not plan['practice'] and plan['kind']=='dev'
        receipts[run]=plan['trace']
        seen=set()
        for state in samples(directory):
            if not state.get('chapter') or 'Castle' in state['chapter'] or state.get('blocked'):continue
            held=[q for q in state.get('slots') or [] if q]
            if held:
                for row in held:observed.setdefault(row.split('|')[0],row)
                sig=(state['skull'],state['nextSkull'],tuple(sorted(held)))
                bundles[sig]=(state['skull'], state['nextSkull'],state['rank'],state['otherRank'], state['chapter'][-1],state['difficulty'],held)
            for i,st in enumerate(state.get('stock') or []):
                if not st.startswith('Item|'):continue
                sid=state['objectIds'][i]
                if sid in seen:continue
                seen.add(sid)
                name=st.split('|')[1]
                if state['currency'][i]=='DarkQuartz' and state['prices'][i]>0:continue
                row=st[5:];observed.setdefault(name,row)
                counts[row]+=1
                pool[row.split('|')[-1]].add(row)
    for ch,room,items,q,hp,maxhp,g in legacy:
        known=[observed[x] for x in items if x in observed]
        if len(known)>=max(2,len(items)*.65):
            bundles[('Skul','',tuple(sorted(known)))]=('Skul','','Common','',ch[-1],-1,known)
    rng=random.Random(1129)
    target=[]
    groups=collections.defaultdict(list)
    for a,b,r,t,ch,dm,held in bundles.values():
        if not ch.isnumeric():continue
        groups[(min(3,(len(held)-1)//3),'solo' if not b else 'pair')].append((a,b,r,t,ch,dm,held))
    for key,part in sorted(groups.items()):
        rng.shuffle(part)
        for a,b,r,t,ch,dm,held in part[:18]:
            target.append('\t'.join([a,b,r,t,str(ch),str(dm)]+held))
    offers=[]
    for rank,part in sorted(pool.items()):
        for row in sorted(part):
            weight=round((max(1,counts[row])+min(40,prior[row.split('|')[0]]))**.5*2)
            offers.append(str(weight)+'\t'+row)
    result=dict(version=1,builds=target,offers=offers)
    path=models/'pool.json'
    path.write_text(json.dumps(result,ensure_ascii=False,separators=(',',':')),encoding='utf8')
    stats=dict(real_source_runs=receipts,historical_loadouts=len(legacy),catalog=len(observed),eligible=len(offers),
        contexts=len(target),tiers={k:len(value) for k,value in pool.items()},groups={str(k):len(v) for k,v in groups.items()},
        sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    (models/'pool_fit.json').write_text(json.dumps(stats,indent=2),encoding='utf8')
    print(stats['historical_loadouts'],stats['eligible'],stats['contexts'],stats['tiers'],stats['groups'])
if __name__=='__main__':main()
