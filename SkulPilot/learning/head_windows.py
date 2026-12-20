"""Measure sustained combat with the two heads equipped during the same encounter.
Discard partial & interrupted windows. Results are observational, not swap counterfactuals.
"""
from pathlib import Path
import argparse,collections,gzip,json,math,sys,re
import numpy as np
try:from orjson import loads
except ImportError:from json import loads
try:from motion import read
except ImportError:
    sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'outputs/SkulPilot/learning'))
    from motion import read
GRADE={'Common':0,'Rare':1,'Unique':2,'Legendary':3}
def canonical(s):
    return re.sub(r'_[0-9]+$','',s or '').casefold()
def windows(p,r,length=96):
    progress=[loads(l) for l in (p/'progress.jsonl').read_bytes().splitlines()]
    history=collections.defaultdict(list)
    for q in progress:
        if q['skull'] and q.get('nextSkull') and q['chapter'] and q['chapter'][-1].isdigit():
            history[q['room']].append(q)
    a,names=read(p)
    if len(a)==0:return
    first=np.flatnonzero(np.r_[True,np.diff(a[:,0])>0])
    x=a[first];frames=x[:,0].astype(int)
    # Keep one row per observed tick. Group local threats from that same tick.
    mh=np.maximum(0,np.abs(a[:,8]-a[:,24])-a[:,18]*.5-a[:,28])
    mv=np.maximum(0,np.maximum(a[:,9]-a[:,25]-a[:,29],a[:,25]-a[:,9]-a[:,19]))
    ok=(a[:,12]>0)&(a[:,17]<1)&(a[:,3]<=4)
    close=ok&(mh<6)&(mv<3)
    count=np.add.reduceat(close.astype(int),first)
    gap=np.minimum.reduceat(np.where(ok,mh+1.5*mv,15),first)
    heavy=np.maximum.reduceat(np.where(a[:,3]<=3,a[:,3],0),first)
    ceiling=np.maximum.reduceat(np.where(close,a[:,13],0),first)
    wind=np.minimum.reduceat(np.where(close,a[:,56],120),first)
    belt=np.r_[0,np.flatnonzero((np.diff(frames)>12)|(np.diff(x[:,1])!=0)|(np.diff(x[:,36])!=0))+1,len(x)]
    for l,h in zip(belt,belt[1:]):
        if frames[h-1]-frames[l]<length:continue
        area=int(x[l,1])
        if area not in history:continue
        who=names[int(x[l,36])]
        # Initial state and equipped pair must have been observed before the sample.
        head=canonical(who)
        if not head:continue
        record=history[area];j=0
        swapped=l>0 and frames[l]-frames[l-1]<9 and x[l-1,1]==area and x[l,36]!=x[l-1,36]
        for frame in range(frames[l]+9,frames[h-1]-length+1,length):
            i=frames.searchsorted(frame);z=frames.searchsorted(frame+length)
            if z>=h or frames[z]-frames[i]>length+3:continue
            while j+1<len(record) and record[j+1]['frame']<=frames[i]:j+=1
            q=record[j]
            if q['frame']>frames[i] or frames[i]-q['frame']>580:continue
            if who not in (q['skull'],q['nextSkull']):continue
            other=q['skull'] if who==q['nextSkull'] else q['nextSkull']
            rank={q['skull']:GRADE.get(q['rank'],-1),q['nextSkull']:GRADE.get(q['otherRank'],-1)}
            if min(rank[who],rank[other])<0 or other==who:continue
            if count[i]<1 or np.mean(count[i:z]>0)<.22:continue
            if x[i,62]<50 or x[z,62]<50 or abs(x[i,62]-x[z,62])>max(55,x[i,62]*.28):continue
            dmg=x[z,35]-x[i,35];taken=x[z,34]-x[i,34]
            cap=x[i,62]
            if dmg<0 or taken<0 or dmg>140000 or taken>cap*2:continue
            slots=tuple(sorted(q['slots'] or []));powers=tuple(sorted(q['upgrades'] or []))
            signature=';'.join(slots)+'#'+';'.join(powers)+'#'+(q.get('essence') or '')
            yield dict(seed=r['request']['seed'],name=p.name,room=area,frame=int(frames[i]),mode=r['request']['difficulty'],chapter=int(q['chapter'][-1]),
                key=signature,h=who,o=other,a=head,b=canonical(other),tier=rank[who],other=rank[other],
                life=round(float(x[i,32]/cap),4),cap=float(cap),armor=float(x[i,33]),gap=round(float(gap[i]),3),crowd=int(count[i]),
                maxFoe=float(ceiling[i]),major=int(heavy[i]),anticipate=bool(wind[i]<15),dash=bool(x[i,40]),ground=bool(x[i,31]),ready=bool(x[i,42]),
                immune=bool(x[i,43]),opening=bool(swapped and frame-frames[l]<length),age=int(frames[i]-frames[l]),switched=bool(swapped),
                dealt=float(dmg),taken=float(taken),delta=float(x[z,32]-x[i,32]),endArmor=float(x[z,33]),exposure=round(float((count[i:z]>0).mean()),4))
def develop(root):
    for p in sorted(Path(root).glob('*/result.json')):
        r=loads(p.read_bytes())
        if r.get('kind')!='dev' or r.get('practice')or not r.get('audited')or r['status']=='error':continue
        if not (p.parent/'motion.raw.deflate').is_file():continue
        if r.get('ending','mirror')!='mirror':continue
        yield p.parent,r
def generate(root,cache,end=96):
    cache.parent.mkdir(exist_ok=True,parents=True)
    N=0;ids=set();seeds=set()
    with gzip.open(cache,'xt',compresslevel=3,encoding='utf8')as f:
        for k,(path,r) in enumerate(develop(root),1):
            n=0
            for q in windows(path,r,end):
                print(json.dumps(q,separators=(',',':'),allow_nan=False),file=f)
                ids.add(q['name']);seeds.add(q['seed']);n+=1
            N+=n
            if k%10==0:print(k,path.name,N,flush=True)
    print(len(ids),'trials',len(seeds),'seeds',N,'windows',cache.stat().st_size,flush=True)
def dataset(cache):
    with gzip.open(cache,'rb')as f:return [loads(row) for row in f]
def paired(rows):
    groups=collections.defaultdict(lambda:collections.defaultdict(list))
    for q in rows:
        a,b=sorted((q['h'],q['o']))
        groups[q['seed'],q['name'],q['room'],q['key'],a,b][q['h']].append(q)
    return [(arms[a],arms[b]) for (seed,run,room,key,a,b),arms in groups.items()if arms[a] and arms[b]]
def report(rows):
    pair=paired(rows)
    print('paired encounters',len(pair),'paired windows',sum(len(a)+len(b)for a,b in pair),'groups',len(set(a[0]['seed']for a,b in pair)))
    print('broad',collections.Counter(q['a']for q in rows).most_common(25))
    print('paired',collections.Counter((a[0]['a'],b[0]['a'])for a,b in pair).most_common(22))
    print('boss',collections.Counter((a[0]['a'],b[0]['a'])for a,b in pair if max(q['major']for q in a+b)>=2).most_common(18))
if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('root',type=Path);cli.add_argument('cache',type=Path);cli.add_argument('--window',default=96,type=int)
    a=cli.parse_args()
    if not a.cache.exists():generate(a.root,a.cache,a.window)
    report(dataset(a.cache))
