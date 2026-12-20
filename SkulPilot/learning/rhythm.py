"""Estimate the risk of a new hit from motion history when live attack bounds disappear.

Use only time already elapsed in a visible motion, the last named clip, current position
and current action duration. Censor evasion/invulnerability before a label can be observed.
Data partition is by run and seed. This diagnostic does not measure win rates.
"""
from pathlib import Path
import numpy as np
import itertools,json,argparse,collections
from motion import groups

def motions(names,a):
    unit=names[int(a.unit[0])].replace('(Clone)','')
    ids=np.arange(len(a))
    prev=np.maximum.accumulate(np.where(a.pose>0,ids,-1))
    valid=(prev>=0)&(a.frame-a.frame[prev]<231)
    code=np.where(a.pose>0,a.pose,-a.pose[prev]).astype(int)
    labels={i:unit+'|'+('~' if i<0 else '')+names[abs(i)] for i in set(code)}
    duration=a.duration.copy()
    time=a.time.copy()
    empty=(a.pose==0)&(duration<=0)
    time[empty]=(a.frame[empty]-a.frame[prev[empty]])/60.
    duration[empty]=0
    valid&=(a.frozen==0)&(time<6.5)&(time>=0)&((a.rate>0)|empty)
    valid&=(duration>0)|(a.pose==0)
    t=np.floor(time*20+.001).astype(int)
    end=np.floor((duration-time)*20+.001).astype(int)
    return valid,code,labels,t,end

def rows(path):
    for n,e,a in groups(path,(2,3)):
        if len(a)<10:continue
        ok,code,labels,t,end=motions(n,a)
        where=np.arange(len(a))
        # Refresh the target on a new impact. Do not train one sample for every tick
        # inside inescapable multi-hit sequences.
        fired=np.flatnonzero(a.harm>0)
        if not len(fired):continue
        hits=fired[np.r_[True,np.diff(a.frame[fired])>12]]
        stop=np.flatnonzero((a.immune>0)|np.r_[np.diff(a.frame)>1,True])
        future=hits[np.minimum(len(hits)-1,np.searchsorted(hits,where))]
        censored=stop[np.searchsorted(stop,where)]
        dt=a.frame[future]-a.frame
        pos=(dt>=2)&(dt<=11)&(future<=censored)
        valid=ok&(a.immune==0)&(pos|((censored-where>10)&((dt>11)|(dt<0))))
        indexes=np.flatnonzero(valid)
        if len(indexes)==0:continue
        dx=(a.px-a.x)*np.where(a.face>=0,1,-1)
        dy=a.py-a.y
        # Do not mix the two clocks. A dash whose duration changes with distance
        # may align on contact relative to the end instead of the start.
        for clock,stamp in (('E',t),('R',end)):
            selected=indexes if clock=='E' else indexes[(end[indexes]>=0)&(end[indexes]<64)]
            if len(selected)==0:continue
            matrix=np.column_stack((code[selected],stamp[selected]))
            order=np.lexsort((matrix[:,1],matrix[:,0]))
            matrix=matrix[order]
            cuts=np.flatnonzero(np.r_[True,np.any(np.diff(matrix,axis=0)!=0,axis=1),True])
            s=selected[order]
            for left,right in zip(cuts[:-1],cuts[1:]):
                sub=s[left:right]
                i=sub[0]
                yes=sub[pos[sub]]
                vals=np.column_stack((dx[yes],dy[yes],dt[yes],a.harm[future[yes]])) if len(yes) else None
                yield labels[code[i]]+'|'+clock+str(stamp[i]),len(sub),vals

def fit(paths):
    total=collections.Counter()
    positive=collections.defaultdict(list)
    origins=collections.Counter()
    for p in paths:
        seen=set()
        for key,n,values in rows(p):
            total[key]+=n
            if values is not None:
                positive[key].append(values)
                seen.add(key)
        origins.update(seen)
    table={}
    for key in sorted(positive):
        v=np.vstack(positive[key])
        N=total[key];h=len(v)
        if h<4 or origins[key]<2:continue
        p=(h+.9)/(N+12)
        if p<.105:continue
        x,y=np.quantile(v[:,:2],.04,axis=0)
        r,t=np.quantile(v[:,:2],.96,axis=0)
        eta=float(np.median(v[:,2]))
        loss=float(np.clip(v[:,3],1,70).mean())
        table[key]=[round(float(x),4) for x in [x,y,r,t,eta,p,loss,h,N,origins[key]]]
    return table

def assess(table,paths):
    sums=collections.defaultdict(collections.Counter)
    for path in paths:
        for names,e,a in groups(path,(2,3)):
            if not len(a) or not np.any(a.harm>0):continue
            ok,c,labels,t,end=motions(names,a)
            score=np.zeros(len(a))
            relx=(a.px-a.x)*np.where(a.face>=0,1,-1)
            rely=a.py-a.y
            for i in np.flatnonzero(ok & (a.immune==0)):
                prefix=labels[c[i]]
                for kind,j in (('E',t[i]),('R',end[i])):
                    key=prefix+'|'+kind+str(j)
                    row=table.get(key)
                    if row is None:continue
                    l,b,r,u,delay,prob,loss,h,N,support=row
                    if not l-1.35<=relx[i]<=r+1.35 or not b-1.2<=rely[i]<=u+1.2:continue
                    score[i]=max(score[i],prob*(.55+.45*min(loss/22.,1.5)))
            fired=np.flatnonzero(a.harm>0)
            onsets=fired[np.r_[True,np.diff(a.frame[fired])>12]]
            for threshold in (.13,.18,.23,.28,.33,.4):
                warn=score>=threshold
                row=sums[threshold]
                row['eligible']+=int((ok&(a.immune==0)).sum())
                row['warnings']+=int(warn.sum())
                row['events']+=len(onsets)
                for h in onsets:
                    window=slice(max(0,h-11),max(0,h-1))
                    if warn[window].any():row['warned']+=1
                    if np.any(a.dash[window]):
                        row['dash_available']+=1
                        if np.any(warn[window] & (a.dash[window]>0)):row['ready_warned']+=1
    return {str(k):dict(v) for k,v in sums.items()}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('work',type=Path)
    parser.add_argument('dest',type=Path)
    parser.add_argument('--train',nargs='+',required=True)
    parser.add_argument('--holdout',nargs='+',required=True)
    a=parser.parse_args()
    def source(tag):
        d=a.work/('practice' if tag.startswith('pp') else 'runs')/tag
        def meta(f):return json.loads(f.read_text(encoding='utf-8'))
        if (d/'practice.json').exists():
            row=meta(d/'practice.json')
            if not(row.get('practice') and row.get('matched') and not row['counted'] and row['closed'] and row['removed'] and row['save_unchanged']):raise ValueError(tag)
            kit=meta(a.work/'runs'/row['source']/'result.json')
            if row['trace']!=kit['trace'] or kit['kind']!='dev':raise ValueError('unverified source '+tag)
        else:
            row=meta(d/'result.json')
            if row['kind'] not in ('dev','probe') or not row['audited'] or not row['safety']['save_unchanged']:raise ValueError(tag)
        return d,row['request']['seed']
    paths={tag:source(tag) for tag in a.train+a.holdout}
    seeds=sorted(set(paths[tag][1] for tag in a.train))
    testseeds=sorted(set(paths[tag][1] for tag in a.holdout))
    if set(seeds)&set(testseeds):raise ValueError('split collision')
    table=fit([paths[tag][0] for tag in a.train])
    test=assess(table,[paths[tag][0] for tag in a.holdout])
    report=dict(version=1,train=a.train,holdout=a.holdout,train_seeds=seeds,holdout_seeds=testseeds,windows=len(table),diagnostics=test)
    a.dest.mkdir(parents=True,exist_ok=True)
    print(json.dumps(report))
    (a.dest/'rhythm_fit.json').write_text(json.dumps(report,indent=1),encoding='utf-8')
    (a.dest/'rhythm.json').write_text(json.dumps(dict(keys=list(table),values=list(itertools.chain.from_iterable(table.values()))),allow_nan=False,separators=(',',':')),encoding='utf-8')
if __name__=='__main__':main()
