"""Estimate stationary high-cost attack volumes and their visible precursors.

Summaries are indexed by actor/clip, never by level or seed. The production model
contains only geometry, time and reliability estimates, no recorded command masks.
"""
import collections,argparse,json,itertools
from pathlib import Path
import numpy as np
from motion import groups

def sequences(path):
    for names,e,a in groups(path,(2,3)):
        if len(a)<60:continue
        seen=a.right>a.left
        if not seen.any():continue
        unit=names[int(a.unit[0])].replace('(Clone)','')
        cuts=np.flatnonzero(np.r_[True,(np.diff(a.pose)!=0)|(np.diff(a.time)<-.1)|(np.diff(a.frame)>2),True])
        for i,j in zip(cuts[:-1],cuts[1:]):
            if not a.pose[i] or not .1<a.duration[i]<8 or j-i<7: continue
            label=unit+'|'+names[int(a.pose[i])]
            prev=None
            if i:
                k=i-1
                while k>0 and not a.pose[k] and a.frame[i]-a.frame[k]<8:k-=1
                if a.pose[k] and a.pose[k]!=a.pose[i] and a.frame[i]-a.frame[k]<8:
                    prev=unit+'|'+names[int(a.pose[k])]
            active=np.flatnonzero(seen[i:j])+i
            if len(active)<6:
                yield label,prev,None
                continue
            first=active[0]
            # Only an attack whose area stays in place can be treated as occupied terrain.
            start=a.x[i];height=a.y[i]
            l=a.left[active]-start;r=a.right[active]-start
            if a.face[i]<0:l,r=-r,-l
            b=a.bottom[active]-height;t=a.top[active]-height
            gap=np.max(np.diff(a.frame[active]))
            drift=max(np.ptp((l+r)/2),np.ptp((b+t)/2))
            if drift>1.5 or gap>9 or np.ptp(a.x[active])>.8 or np.ptp(a.y[active])>.8 or max(r)-min(l)>13:
                yield label,prev,None
                continue
            horizon=np.searchsorted(a.frame,a.frame[j-1]+210)
            scale=max(1,a.maximum[first])
            harm=float(a.harm[first:j].sum())/scale
            regain=float(np.maximum(0,np.diff(a.life[first:horizon])).sum())/max(1,a.cap[i])
            # A possible interrupted sequence is evidence for danger, but the longest
            # examples supply the size of the window.
            # Compare actual horizontal motion with a freely moving character.
            # Positive residuals mean that standing just outside the box is unsafe.
            ticks=np.arange(i,j-1)
            fx=a.px[ticks]-a.x[ticks]
            key=a.key[ticks].astype(int)
            sign=np.sign(fx)
            desired=(((key&2)>0).astype(int)-((key&1)>0).astype(int))*sign
            move=(a.px[ticks+1]-a.px[ticks])*sign
            valid=(abs(fx)>2.0)&(a.ground[ticks]>0)&(a.immune[ticks]==0)&(a.harm[ticks]==0)&(desired>=0)&(abs(move)<.29)&((key&~3)==0)
            residual=desired[valid]*.083333-move[valid]
            drag=max(0,float(np.median(residual))) if len(residual)>=3 else 0.
            s=[min(l),min(b),max(r),max(t),a.time[first],a.time[active[-1]],a.duration[i],
               len(active),harm,regain,drag]
            yield label,prev,s

def train(paths):
    data=collections.defaultdict(list);total=collections.Counter()
    distinct=collections.defaultdict(set);previous=collections.Counter()
    conditional=collections.defaultdict(collections.Counter)
    for path in paths:
        for key,prev,row in sequences(path):
            total[key]+=1
            if prev:
                previous[prev]+=1;conditional[prev][key]+=1
            if row is not None:
                data[key].append(row)
                distinct[key].add(str(path))
    bank={};notes={}
    for k in sorted(data):
        if len(distinct[k])<2:continue
        a=np.asarray(data[k]);n=len(a);rate=n/total[k]
        lo=np.quantile(a,.05,axis=0)
        hi=np.quantile(a,.95,axis=0)
        if rate<.32 or hi[7]<12 or hi[2]-lo[0]>13 or hi[3]-lo[1]>14:continue
        if hi[4]-lo[4]>.6 or max(hi[:4]-lo[:4])>1.8:continue
        prior=(float(np.minimum(a[:,8],1).sum())+float(np.minimum(a[:,9],.25).sum())*3)/(n+4)
        notes[k]=dict(samples=n,episodes=len(distinct[k]),consistency=round(rate,4),cost=round(prior,4),longest=int(max(a[:,7])),
                      median_hit=round(float(np.median(a[:,8])),4),mean_regen=round(float(np.mean(a[:,9])),5))
        if prior<.024 or max(a[:,7])<16:continue
        end=max(a[:,5])
        if np.mean(a[:,9])>.018 or end>hi[6]-.25:end=hi[6]
        drag=float(np.quantile(a[:,10],.80))
        drag=drag if (a[:,10]>.095).sum()>=2 else 0.
        notes[k]['drag']=round(drag,5)
        row=[lo[0],lo[1],hi[2],hi[3],lo[4],end,prior,rate,drag,0]
        bank[k]=row
    for prev,nexts in conditional.items():
        k,n=nexts.most_common(1)[0]
        if n<4 or n/previous[prev]<.75 or k not in bank or prev in bank:continue
        row=bank[k].copy()
        if row[6]<.04:continue
        row[-1]=1;row[-3]=n/previous[prev]
        bank[prev]=row
    return {k:[round(float(x),5) for x in v] for k,v in bank.items()},notes
def main():
    p=argparse.ArgumentParser()
    p.add_argument('work',type=Path);p.add_argument('out',type=Path)
    p.add_argument('names',nargs='+')
    a=p.parse_args()
    d=[];seeds=set()
    for name in a.names:
        practice=name.startswith('pp')
        loc=a.work/('practice' if practice else 'runs')/name
        row=json.loads((loc/('practice.json' if practice else 'result.json')).read_bytes())
        if practice:
            assert row['practice'] and not row['counted'] and row['matched'] and row['closed'] and row['removed'] and row['save_unchanged']
            original=json.loads((a.work/'runs'/row['source']/'result.json').read_bytes())
            assert original['trace']==row['trace'] and original['kind']=='dev'
        else:
            assert row['kind']=='dev' and row.get('audited') and row['safety']['save_unchanged']
        d.append(loc);seeds.add(row['request']['seed'])
    bank,details=train(d)
    print('identified',len(details),'active or predictive',len(bank))
    for k,v in bank.items():print(k,*[round(x,3) for x in v])
    a.out.mkdir(exist_ok=True,parents=True)
    (a.out/'fields.json').write_text(json.dumps(dict(keys=list(bank),values=list(itertools.chain.from_iterable(bank.values()))),separators=(',',':'),allow_nan=False),encoding='utf8')
    (a.out/'fields_fit.json').write_text(json.dumps(dict(train=a.names,seeds=sorted(seeds),details=details),indent=1,allow_nan=False),encoding='utf8')
if __name__=='__main__':main()

