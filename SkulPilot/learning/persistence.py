"""Estimate the temporal footprint of stationary, already telegraphed sweep volumes.

No attack names, room IDs, game outcomes or future actions are features.
An overlap cannot establish whether a character would actually have taken damage.
"""
from pathlib import Path
import collections,json,argparse,math,sys
import numpy as np
try:import motion
except ImportError:
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'outputs/SkulPilot/learning'))
    import motion
N=13
def load(p):return json.loads(p.read_bytes())
def dataset(work,tags):
    for tag in tags:
        practice=tag.startswith('pp')
        loc=work/('practice' if practice else 'runs')/tag
        meta=load(loc/('practice.json' if practice else 'result.json'))
        if practice:
            assert all((meta['practice'],meta['matched'],meta['save_unchanged'],meta['removed'],meta['closed'],not meta['counted']))
            src=load(work/'runs'/meta['source']/'result.json')
            assert src['kind']=='dev' and meta['trace']==src['trace'] and src['audited']
        else:assert meta['kind']=='dev' and meta['audited'] and not meta['practice'] and meta['safety']['save_unchanged']
        for labels,e,a in motion.groups(loc,(2,3)):
            mask=np.asarray([k for k,s in enumerate(labels) if s.startswith('SweepAttack')])
            use=np.flatnonzero(np.isin(a.telegraph,mask)&(a.r-a.l>.05)&(a.t-a.b>.05)&(a.eta<5)&(a.eta>=-.025))
            if not len(use):continue
            # The most imminent warning is recorded at every frame. Collapse
            # its approach into one observation before measuring area duration.
            for b in np.split(use,np.flatnonzero((np.diff(use)>1)|(np.diff(a.eta[use])>.5))+1):
                i=b[np.argmin(a.eta[b])]
                t=int(a.frame[i])+round(float(a.eta[i]))
                q=np.arange(max(0,i-1),min(len(a),i+N+6))
                if int(a.frame[q[-1]])<t+N-1 or len(q)<N or np.max(np.diff(a.frame[q]))>1:continue
                err=np.maximum.reduce([np.abs(a.l[i]-a.left[q]),np.abs(a.b[i]-a.bottom[q]),np.abs(a.r[i]-a.right[q]),np.abs(a.t[i]-a.top[q])])
                observed=np.zeros(N);hits=np.zeros(N)
                j=q[(err<.09)&(a.frame[q]>=t)&(a.frame[q]<t+N)]
                offsets=a.frame[j].astype(int)-t
                observed[offsets]=1.;hits[offsets]=(a.harm[j]>0)
                diag=math.hypot(a.r[i]-a.l[i],a.t[i]-a.b[i])
                key=round(math.log2(max(.5,diag))*4)
                yield key,int(meta['request']['seed']),observed,hits,tag,int(a.frame[i]),float(diag)
def train(rows):
    totals=collections.defaultdict(lambda:np.zeros(N));counts=collections.Counter()
    independent=collections.defaultdict(set)
    for key,seed,observed,*_ in rows:
        totals[key]+=observed;counts[key]+=1;independent[key].add(seed)
    ids=[];forecast=[];stats=[]
    for key in sorted(counts):
        n=counts[key]
        if n<12 or len(independent[key])<3:continue
        base=np.zeros(N);base[1]=1
        mean=(totals[key]+base*4)/(n+4.)
        ids.append(int(key));forecast.extend(round(float(t),6)for t in mean)
        stats.append(dict(bin=key,diagonal=2**(key/4),n=n,seeds=len(independent[key]),mean=mean.tolist()))
    return dict(bins=ids,window=N,values=forecast),stats
def evaluate(rows):
    seeds=sorted({row[1]for row in rows})
    base=np.zeros(N);base[1]=1
    records=[]
    for g in seeds:
        _,stats=train([q for q in rows if q[1]!=g]);prior={q['bin']:np.array(q['mean']) for q in stats}
        for key,seed,y,h,tag,frame,diag in rows:
            if seed!=g:continue
            q=prior.get(key,base)
            records.append(dict(seed=g,matched=key in prior,large=bool(diag>8.),ref=float(np.mean((y-base)**2)),
              estimate=float(np.mean((y-q)**2)),omissions=int(h[base<.25].sum()),new=int(h[q<.25].sum()),contacts=int(h.sum())))
    def summary(rows):
        return dict(n=len(rows),covered=sum(int(r['matched'])for r in rows),seeds=len(set(r['seed'] for r in rows)),
             error=np.mean([[r['ref'],r['estimate']]for r in rows],axis=0).tolist(),
             events=sum(r['contacts']for r in rows),omissions=[sum(r[k]for r in rows)for k in ('omissions','new')])
    return dict(all=summary(records),broad=summary([r for r in records if r['large']]))
def build(work,out,tags):
    rows=list(dataset(work,tags))
    model,details=train(rows);cv=evaluate(rows)
    doc=dict(train=tags,seeds=sorted({r[1] for r in rows}),validation=cv,estimates=details)
    out.mkdir(exist_ok=True,parents=True)
    (out/'persistence.json').write_text(json.dumps(model,separators=(',',':'),allow_nan=False),encoding='utf8')
    (out/'persistence_fit.json').write_text(json.dumps(doc,ensure_ascii=False,indent=1,allow_nan=False),encoding='utf8')
    print(json.dumps(cv))
    for row in details:
        if row['diagonal']>7:print(row['bin'],round(row['diagonal'],1),row['n'],row['seeds'],np.round(row['mean'],2))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('work',type=Path);p.add_argument('out',type=Path);p.add_argument('tags',nargs='+')
    o=p.parse_args();build(o.work,o.out,o.tags)

