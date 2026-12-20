"""Estimate a shrinkage prior for early mirror pairs on development encounters.
One vote per seed and pair within a role. Observational, not a causal tier list.
"""
from pathlib import Path
import json,math,sys,argparse,collections,statistics,hashlib
import numpy as np

def sample(row):
    cap=max(1,row['cap']);duration=max(row['duration'],1)
    # Bounded exchange value, with deaths and loss of the one resurrection charged separately.
    net=max(-.33,min(1.2,(row['start']-row['finish'])/cap))
    burst=np.clip(math.log((row['dps']+8)/60),-1.7,1.6)
    cost=min(1.,row['incoming']/(cap+duration*3.0))
    return float(.53*burst-1.65*net-.45*cost-.97*row['life_lost']-1.45*(row['end']=='death'))
def context(r):
    return [1,r['chapter']-1,int(r['kind']=='boss'),int(r['kind']=='elite'),min(r['enemies']/14,2.5),
            min(r['max_group']/8,2),min(1.6,r['gear_count']/8),min(2.,math.log1p(r['threat'])/7.5),
            (r['cap']-170)/100,1-r['start']/max(1,r['cap'])]
def estimate(rows):
    x=np.asarray([context(r) for r in rows]);y=np.asarray([sample(r) for r in rows])
    n=collections.Counter(r['seed'] for r in rows)
    w=np.asarray([1/math.sqrt(n[r['seed']]) for r in rows]);w/=w.mean()
    reg=np.eye(x.shape[1])*3;reg[0,0]=.00001
    theta=np.linalg.solve(x.T@(x*w[:,None])+reg,x.T@(w*y))
    groups=collections.defaultdict(list);prior={}
    for r,resid in zip(rows,y-x@theta):
        team='|'.join(r['team'])
        groups[(team,r['seed'])].append(float(resid))
    for team in sorted(set(t for t,k in groups)):
        effects=[float(np.mean(z)) for (t,k),z in groups.items() if t==team]
        count=sum(len(z) for (t,k),z in groups.items() if t==team)
        value=statistics.mean(effects);scatter=statistics.pstdev(effects)
        certainty=(len(effects)/(len(effects)+2.0))*(count/(count+5.)) * min(1.,max(0,(len(effects)-1)/2))
        prior[team]=dict(utility=float(value),spread=scatter,seedCount=len(effects),encounters=count,score=round(float(np.clip(125*certainty*(value-.12*scatter),-22,22)),4))
    return theta,prior
def main():
    p=argparse.ArgumentParser()
    p.add_argument('data',type=Path);p.add_argument('out',type=Path);p.add_argument('--exclude',nargs='*',default=[])
    args=p.parse_args();rows=[];sources={}
    for f in sorted(args.data.glob('*.json')):
        if f.stem in args.exclude:continue
        d=json.loads(f.read_text(encoding='utf8'))
        examples=[r for r in d if r['mode']==10 and r['chapter']==1 and r['kind']!='boss' and r['duration']>=6 and r['end']!='stalled' and '' not in r['team']]
        if examples:
            sources[f.stem]=d[0]['trace'];rows.extend(examples)
    theta,table=estimate(rows);cv={}
    for k in sorted(set(q['seed'] for q in rows)):
        train=[r for r in rows if r['seed']!=k];test=[r for r in rows if r['seed']==k]
        if len(train)<20:continue
        b,priors=estimate(train)
        e=[];base=[];used=0
        for r in test:
            delta=sample(r)-float(b@context(r));base.append(delta**2)
            prior=priors.get('|'.join(r['team']),{}).get('score',0)/125
            if prior!=0:used+=1
            e.append((delta-prior)**2)
        cv[k]=dict(samples=len(test),used=used,baseline_mse=float(np.mean(base)),adjusted_mse=float(np.mean(e)))
    total=sum(r['samples'] for r in cv.values())
    before=sum(r['samples']*r['baseline_mse'] for r in cv.values())/max(1,total)
    after=sum(r['samples']*r['adjusted_mse'] for r in cv.values())/max(1,total)
    # Estimate uncertainty in the team correction by pooling between-seed
    # dispersion. One map revisited repeatedly must not supply many votes.
    df=sum(max(0,q['seedCount']-1) for q in table.values())
    pooled=math.sqrt(sum(q['spread']**2*q['seedCount'] for q in table.values())/max(df,1))
    for q in table.values():
        n=q['seedCount']
        sd=math.sqrt((n*q['spread']**2+3*pooled**2)/(n+3))
        q['uncertainty']=round(125*sd/math.sqrt(1+n*q['encounters']/(q['encounters']+4)),4)
    model=dict(version=2,teams=list(table),bias=[v['score'] for v in table.values()],
               uncertainty=[v['uncertainty'] for v in table.values()],unseen=round(125*pooled,4))
    report=dict(pooled_spread=pooled,samples=len(rows),seeds=len(set(r['seed'] for r in rows)),source_traces=sources,theta=theta.tolist(),
        scores=table,cv=cv,baseline=before,adjusted=after)
    args.out.mkdir(parents=True,exist_ok=True)
    for name,obj in [('opening',model),('opening_fit',report)]:
        (args.out/(name+'.json')).write_text(json.dumps(obj,ensure_ascii=False,indent=2),encoding='utf8')
    print('observations',len(rows),len(cv),'seeds; errors',before,after)
    for key,d in sorted(table.items(),key=lambda z:-z[1]['score']):print(key,d['encounters'],d['seedCount'],d['score'])
if __name__=='__main__':main()
