"""Short-horizon outcome comparison of successful skill launches.

A timed input alone is not a launch. Use subsequent in-game action telemetry.
Subtract the same head's performance in comparable encounters and pool by seed.
Only within-kit choices receive an estimate. Effects from simultaneous procs,
previous skills and team members can contribute to the measured returns.
"""
import argparse,json,math,collections
from pathlib import Path
import numpy as np
from motion import read
try:from orjson import loads
except ImportError:from json import loads

def extracts(folder):
    info=loads((folder/'result.json').read_bytes())
    if not (info.get('kind')=='dev' and info.get('audited') and not info['practice'] and info['status']!='error'):return []
    dense=folder/'motion.raw.deflate'
    if not dense.exists():return []
    skills=collections.defaultdict(collections.Counter)
    for line in (folder/'progress.jsonl').read_bytes().splitlines():
        q=loads(line)
        if q.get('skull') and q.get('skill1'):
            skills[q['room'],q['skull']][q['skill1'],q['skill2']]+=1
    x,n=read(folder)
    if not len(x):return []
    ix=np.flatnonzero(np.r_[True,np.diff(x[:,0])>0]);x=x[ix]
    frame=x[:,0].astype(int)
    command=x[:,44].astype(int)
    cast=(command&384)>0
    if 'Skill' not in n or not np.any(cast):return []
    i=np.flatnonzero(cast)
    first=np.searchsorted(frame,frame[i]+3)
    mid=np.searchsorted(frame,frame[i]+15)
    last=np.searchsorted(frame,frame[i]+48)
    available=last<len(x)
    i,first,mid,last=[z[available] for z in (i,first,mid,last)]
    good=(x[i,1]==x[last,1])&(frame[last]-frame[i]<=51)&(x[first,37]==n.index('Skill'))&(x[i,36]==x[first,36])&((x[i,37]!=n.index('Skill'))|(x[i,39]>=.60))
    rows=[]
    for a,b,c,d in zip(i[good],first[good],mid[good],last[good]):
        head=n[int(x[a,36])]
        rid=int(x[a,1]);pairs=skills.get((rid,head))
        if not pairs:continue
        pair=pairs.most_common(1)[0][0]
        name=pair[1 if command[a]&256 else 0]
        if not name:continue
        move=int(x[b,38]);action=n[move] if move<len(n) else ''
        gap=max(0,abs(float(x[a,8]-x[a,24]))-x[a,18]*.5)
        high=abs(float(x[a,9]-x[a,25]))
        dmg=max(0,float(x[d,35]-x[a,35]))
        hp=max(1,float(x[a,62]))
        exposure=max(0,float(x[d,34]-x[a,34]))/hp
        health=float(x[d,32]-x[a,32])/hp
        free=float(np.mean(x[a:c,43]))
        cancelled=float(np.mean((x[a:c,40]>0)|(x[a:c,43]>0)))
        lock=min(50,int(frame[d]-frame[a]))
        if x[a,40]!=0:
            u=np.flatnonzero(x[b:d+1,40]>0)
            if len(u):lock=int(frame[b+u[0]]-frame[a])
        else:lock=-1
        rows.append(dict(run=folder.name,seed=info['request']['seed'],room=rid,mode=info['request']['difficulty'],actor=head,skill=name,pair=pair,
           frame=int(frame[a]),boss=int(x[a,3]==3),motion=action,gap=round(float(gap),2),high=round(high,2),damage=round(dmg,2),
           hurt=round(exposure,5),net=round(health,5),immune=round(free,4),able=round(cancelled,4),lock=lock))
    return rows

def pairwise(rows):
    # Restrict comparisons to the same run, room, head, and skill pair.
    bins=collections.defaultdict(lambda:collections.defaultdict(list))
    for q in rows:
        team=tuple(q['pair'])
        if not all(team) or team[0]==team[1] or q['gap']>4.5 or q['high']>3.5:continue
        bins[(q['seed'],q['run'],q['room'],q['actor'],tuple(sorted(team)))][q['skill']].append(q)
    out=[]
    for (seed,run,room,head,(a,b)),db in bins.items():
        if not(db[a] and db[b]):continue
        utility=lambda r:math.log1p(r['damage']/50)-2.4*min(.42,r['hurt'])+1.5*max(-.25,min(r['net'],.15))
        diff=np.clip(np.mean([utility(q) for q in db[a]])-np.mean([utility(q) for q in db[b]]),-2.0,2.0)
        out.append((seed,a,b,float(diff),min(len(db[a]),len(db[b]))))
    return out

def fit(votes):
    ids=sorted({k for _,a,b,d,n in votes for k in (a,b)})
    ix={k:i for i,k in enumerate(ids)}
    if not ids:return {}
    total=collections.Counter(x[0] for x in votes)
    counts=collections.defaultdict(set)
    x=np.zeros((len(votes),len(ids)));y=np.zeros(len(votes));w=np.zeros(len(votes))
    for j,(seed,a,b,d,n) in enumerate(votes):
        x[j,ix[a]]=1;x[j,ix[b]]=-1;y[j]=d
        w[j]=min(3,math.sqrt(n))/math.sqrt(max(1,total[seed]/30));counts[a].add(seed);counts[b].add(seed)
    lam=np.diag([6*(1+2/len(counts[k])) for k in ids])
    beta=np.linalg.solve(x.T@(x*w[:,None])+lam,x.T@(w*y))
    return {k:(float(v) if len(counts[k])>1 else 0) for k,v in zip(ids,beta)}
def cv(votes):
    summary=collections.defaultdict(float)
    for group in sorted({s for s,*_ in votes}):
        model=fit([v for v in votes if v[0]!=group])
        for seed,a,b,q,n in votes:
            if seed!=group:continue
            pred=model.get(a,0)-model.get(b,0)
            summary['base']+=q*q;summary['model']+=(pred-q)**2
            summary['n']+=1
            if abs(pred)>.02:
                summary['used']+=1;summary['correct']+=int(q*pred>0)
    for k in ('base','model'):summary[k]/=max(1,summary['n'])
    return dict(summary)

def main():
    pa=argparse.ArgumentParser()
    pa.add_argument('root',type=Path);pa.add_argument('out',type=Path)
    pa.add_argument('--names',nargs='+',required=True)
    args=pa.parse_args();args.out.mkdir(parents=True,exist_ok=True)
    records=[];sources={}
    for name in args.names:
        folder=args.root/name
        res=extracts(folder)
        if res:
            records+=res;sources[name]=loads((folder/'result.json').read_bytes())['trace']
    q=pairwise(records);model=fit(q);checks=cv(q)
    print('exposures',len(records),'matched',len(q),'cross-validation',checks)
    sets=collections.defaultdict(list)
    for v in records:sets[v['skill']].append(v)
    details={};export=dict(names=[],values=[])
    for name,rows in sorted(sets.items()):
        seeds=len({e['seed'] for e in rows});n=len(rows)
        if n<5:continue
        immune=float(np.mean([e['immune'] for e in rows]));active=float(np.mean([e['able'] for e in rows]))
        ready=[e['lock'] for e in rows if e['lock']>=0]
        lag=float(np.mean(ready)) if ready else 30
        weight=min(1,seeds/3)*n/(n+10)
        value=[round(d,5) for d in (model.get(name,0),immune,active,lag,weight)]
        details[name]=dict(observations=n,seeds=seeds,lock_examples=len(ready),delta=value[0],immune=value[1],active=value[2],lag=value[3],confidence=value[4])
        export['names'].append(name);export['values']+=value
        if n>=55:print(name,n,seeds,*value)
    out=dict(version=1,runs=sources,seeds=sorted({r['seed'] for r in records}),launches=len(records),matched=len(q),diagnostics=checks,details=details)
    for key,data in [('skills',export),('skills_fit',out)]:
        (args.out/(key+'.json')).write_text(json.dumps(data,allow_nan=False,indent=1),encoding='utf8')
    (args.out/'matched.json').write_text(json.dumps(q,allow_nan=False),encoding='utf8')
if __name__=='__main__':main()

