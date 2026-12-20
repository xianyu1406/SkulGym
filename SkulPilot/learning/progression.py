"""Estimate fragment yield between an observed grave interaction and its room's exit."""
import argparse,json,collections,hashlib,statistics
from pathlib import Path
def fit(folder,dest):
    observations=collections.defaultdict(lambda:collections.defaultdict(list))
    traces={};totals=collections.Counter()
    for path in sorted(folder.glob('*/audit.json')):
        audit=json.loads(path.read_bytes())
        run=json.loads((path.parent/'result.json').read_bytes())
        log=path.parent/'decisions.jsonl'
        if not (audit['valid'] and run['kind']=='dev' and not run['practice'] and log.is_file()):continue
        seed=run['request']['seed']
        by_room={row[1]:int(row[2][-1]) for row in audit['rooms'] if row[2][-1:].isdigit()}
        first={}
        for line in log.read_bytes().splitlines():
            s=json.loads(line);room=s['room'];ch=by_room.get(room,0)
            if not 1<=ch<=4:continue
            if s['chosen'].startswith(('act Grave','act DeterminedGrave')):first.setdefault(room,s['bones'])
            if s['chosen'].startswith('act gate') and room in first:
                delta=s['bones']-first.pop(room)
                if 0<=delta<=100:
                    observations[ch][seed].append(delta)
                    traces[path.parent.name]=run['trace'];totals[ch]+=1
    quantiles=[];mean={}
    for chapter in range(1,5):
        pool=observations[chapter]
        if not pool:raise ValueError('No examples in chapter '+str(chapter))
        weights=collections.Counter()
        for seed,amounts in pool.items():
            for x in amounts:weights[x]+=1/(len(pool)*len(amounts))
        mean[chapter]=sum(k*v for k,v in weights.items())
        for i in range(12):
            u=(i+.5)/12
            for k in sorted(weights):
                u-=weights[k]
                if u<=0:
                    quantiles.append(k)
                    break
    result=dict(version=1,draws=quantiles)
    info=dict(reference=traces,by_chapter=totals,mean=mean,groups={n:len(pool) for n,pool in observations.items()})
    dest.mkdir(exist_ok=True,parents=True)
    (dest/'progression.json').write_text(json.dumps(result),encoding='utf8')
    (dest/'progression_fit.json').write_text(json.dumps(info,indent=1),encoding='utf8')
    print(totals,mean)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('runs',type=Path);p.add_argument('out',type=Path)
    args=p.parse_args();fit(args.runs,args.out)
