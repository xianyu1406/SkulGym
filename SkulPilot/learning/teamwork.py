"""Team estimates beyond the first chapter, from unassisted development games only.

Each (seed, team) contributes at most one vote to each phase. The fitted response
is a proxy for combat efficiency. No row is treated as a randomized comparison.
"""
from pathlib import Path
from collections import Counter,defaultdict
import json,argparse,math
import numpy as np
from loadout import dataset,context,signals,GRADE

def vector(r):
    ranks=[GRADE.get(g,0) for g in [r['tier'],r['backup']]]
    effects=sum(bool(q) and int(q.split('|')[3])>=1 for q in r['inscriptions'])
    life=max(100,r['cap'])/240
    return context(r)+[max(ranks),min(ranks),effects*.16,life,math.log1p(r['gold'])/9,len(r['powers'] or [])*.25]

def target(r):
    dps,hp=signals(r)
    return .53*dps+1.42*hp-.44*r['life_lost']-.72*(r['end']=='death')

def predict(x,seed,y):
    n=Counter(seed)
    w=np.array([1/math.sqrt(n[k]) for k in seed]);w/=w.mean()
    eye=np.eye(x.shape[1])*3;eye[0,0]=.00001
    for _ in range(3):
        beta=np.linalg.solve(x.T@(x*w[:,None])+eye,x.T@(w*y))
        d=y-x@beta
        w=np.array([1/math.sqrt(n[k]) for k in seed])/np.sqrt(1+(d/.7)**2)
        w/=w.mean()
    return beta
def summarize(rows):
    x=np.array([vector(r) for r in rows],float);g=np.array([r['seed'] for r in rows])
    y=np.array([target(r) for r in rows])
    prior=predict(x,g,y)
    bins=defaultdict(list)
    for r,delta in zip(rows,y-x@prior):
        stage=0 if r['chapter']<=2 else 1
        bins[(stage,'|'.join(r['team']),r['seed'])].append(min(1.25,max(-2.25,float(delta))))
    table={}
    for stage,team in sorted(set((a,b) for a,b,_ in bins)):
        blocks=[v for (a,b,_),v in bins.items() if a==stage and b==team]
        m=np.asarray([np.mean(v) for v in blocks])
        counts=np.asarray([len(v) for v in blocks])
        weights=counts/(counts+8)
        score=float(m@weights/(1.5+weights.sum()))
        spread=float(np.sqrt(np.average(np.square(m-score),weights=weights)))
        table[(stage,team)]=dict(mean=score,sd=spread,seeds=len(blocks),matches=int(counts.sum()),confidence=float(weights.sum()/(1.5+weights.sum())))
    return prior,table
def choose(table,r):
    i=int(r['chapter']>=3);k='|'.join(r['team'])
    row=table.get((i,k))
    return 0. if row is None else row['mean']
def validate(rows):
    results=[]
    for seed in sorted({r['seed'] for r in rows}):
        train=[r for r in rows if r['seed']!=seed]
        hold=[r for r in rows if r['seed']==seed]
        if not hold:continue
        beta,table=summarize(train)
        z=np.asarray([target(r)-np.dot(vector(r),beta) for r in hold])
        f=np.asarray([choose(table,r) for r in hold])
        results.append(dict(seed=seed,count=len(hold),covered=int(np.count_nonzero(f)),
            base=float(np.mean(z**2)),team=float(np.mean((z-f)**2))))
    return results
def main():
    p=argparse.ArgumentParser();p.add_argument('data',type=Path);p.add_argument('out',type=Path)
    p.add_argument('--exclude',nargs='*',default=[])
    args=p.parse_args()
    rows=[r for r in dataset(args.data,args.exclude) if r['mode']==10 and len(r['team'])==2 and all(r['team']) and r['chapter']<=5]
    beta,table=summarize(rows)
    cv=validate(rows)
    names=sorted(set(k for (_,k) in table))
    avg=lambda field:float(np.average([x[field] for x in cv],weights=[x['count'] for x in cv]))
    print(len(rows),len(cv),avg('base'),avg('team'))
    details={};model=dict(teams=names,early=[],late=[],support=[])
    for k in names:
        a=table.get((0,k),{});b=table.get((1,k),{})
        early,late=[float(np.clip(v.get('mean',0.)*98,-25,25)) for v in [a,b]]
        experience=max(a.get('confidence',0),b.get('confidence',0))
        details[k]=dict(early=a,late=b)
        model['early'].append(round(early,5));model['late'].append(round(late,5))
        model['support'].append(round(experience,5))
        if experience>.13:print(k,round(early,2),round(late,2),round(experience,2))
    doc=dict(n=len(rows),seeds=[x['seed'] for x in cv],base=avg('base'),team=avg('team'),by_seed=cv,details=details,source={r['name']:r['trace'] for r in rows})
    args.out.mkdir(exist_ok=True,parents=True)
    for key,value in [('teamwork',model),('teamwork_fit',doc)]:
        (args.out/(key+'.json')).write_text(json.dumps(value,indent=1,allow_nan=False),encoding='utf8')
if __name__=='__main__':main()

