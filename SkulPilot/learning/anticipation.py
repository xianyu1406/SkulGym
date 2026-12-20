"""Model future hostile sweep occupancy from clips observed in earlier battles.

Use timing and facing-relative boxes, without map, room, seed or look-ahead telemetry at inference.
Examples are dynamic sensors from a previously finished run. No screenshots or game assets.
"""
from pathlib import Path
import numpy as np
import argparse,json,collections
from motion import groups
def examples(folder,contacts=False):
    for n,e,a in groups(folder,(0,1,2,3,4)):
        hero=a.kind[0] in (2,3)
        # Position in the current motion, binned using animation time.
        ids=np.where((a.duration>0)&(a.rate>.00001)&(a.frozen==0)&((a.width>.02)|hero)&(a.time<5)&
                     (a.frame<=a.frame[-1]-8))[0]
        if contacts:
            # An earlier contact is a noisy spatial observation for attacks that do not use sweep boxes.
            # Projectiles retain their own continuous tracker.
            h=np.array([k>0 and '(Clone)' not in n[int(k)] for k in a.source]) & (a.right<=a.left) & (a.harm>0)
            if h.any():
                a=a.copy()
                a.left[h]=a.px[h]-np.maximum(.60,a.half[h])
                a.right[h]=a.px[h]+np.maximum(.60,a.half[h])
                a.bottom[h]=a.py[h]-.1
                a.top[h]=a.py[h]+np.maximum(a.tall[h],.65)
        active=np.flatnonzero(a.right>a.left)
        if len(ids)==0 or len(active)==0:continue
        # Future labels, with at least two input frames of lead.
        f=a.frame[ids]
        li=np.searchsorted(a.frame[active],f+3)
        hi=np.searchsorted(a.frame[active],f+11)
        hits=(li!=hi)
        if not hits.any():continue
        # Count as one opportunity per roughly 3 nominal frames in the same motion.
        bins=np.stack((a.pose[ids],np.floor(a.duration[ids]*20+.5),np.floor(a.time[ids]*20+.001)),axis=1).astype(int)
        keys,back=np.unique(bins,axis=0,return_inverse=True)
        nx=np.bincount(back)
        by=collections.defaultdict(list)
        for r in np.where(hits)[0]:
            i=ids[r];h=active[li[r]:hi[r]]
            x=float(a.x[i]);y=float(a.y[i])
            # Use the first part of the attack. Later movement is reflected by new model observations.
            h=h[a.frame[h]<=a.frame[h[0]]+5]
            l,r0=float(a.left[h].min()-x),float(a.right[h].max()-x)
            if a.face[i]<0:l,r0=-r0,-l
            low,top=float(a.bottom[h].min()-y),float(a.top[h].max()-y)
            if max(abs(l),abs(r0),abs(low),abs(top))>45:continue
            contact=int(a.frame[h[0]]-a.frame[i])
            impact=float(np.logical_and.reduce((a.left[h]<a.px[i]+a.half[i],a.right[h]>a.px[i]-a.half[i],a.bottom[h]<a.py[i]+a.tall[i],a.top[h]>a.py[i])).any())
            by[int(back[r])].append([l,low,r0,top,contact,impact])
        for k,(pose,length,tick) in enumerate(keys):
            label=n[pose] if pose<len(n) else ''
            unit=n[int(a.unit[0])].replace('(Clone)','')
            key=f'{label}|{length}|{tick}'
            yield key,unit,int(nx[k]),by[k]
def train(inputs,contacts=False):
    combos=collections.defaultdict(list)
    total=collections.Counter()
    for path in inputs:
        for k,u,count,rows in examples(path,contacts):
            for name in (u+'|'+k,'*|'+k):
                total[name]+=count
                if rows:combos[name].extend(rows)
    data=[]
    for name in sorted(combos):
        hits=combos[name]
        generalized=name.startswith('*|')
        if generalized and (len(hits)<4 or name.startswith('*||')):continue
        n=total[name];m=len(hits)
        prior=(m+1)/(n+2)
        if prior<(.50 if generalized else .32):continue
        p=np.array(hits)
        left,bottom=np.quantile(p[:,0:2],.16,axis=0)
        right,top=np.quantile(p[:,2:4],.84,axis=0)
        row=[left,bottom,right,top,np.median(p[:,4]),prior,np.mean(p[:,5]),m,n]
        data.append(dict(key=name,v=[round(float(x),4) for x in row]))
    return data
def assess(table,paths):
    lookup={row['key']:row['v'] for row in table}
    summary=collections.Counter()
    for path in paths:
        for n,e,a in groups(path,(1,2,3)):
            if not np.any(a.harm>0):continue
            pred=np.zeros(len(a),bool);valid=np.zeros(len(a),bool)
            for i in range(len(a)):
                if a.duration[i]<=0 or a.rate[i]<=0 or a.frozen[i] or a.width[i]<=.02 and a.kind[i]<2 or a.time[i]>=5:continue
                name=n[int(a.unit[i])].replace('(Clone)','')
                k='|'+n[int(a.pose[i])]+'|'+str(int(a.duration[i]*20+.5))+'|'+str(int(a.time[i]*20+.001))
                row=lookup.get(name+k) or lookup.get('*'+k)
                if row is None:continue
                valid[i]=True
                l,b,r,t,eta,confidence,rate,m,count=row
                if a.face[i]<0:l,r=-r,-l
                x=a.x[i]-a.px[i];y=a.y[i]-a.py[i]
                pred[i]=(x+l<a.half[i]+.4 and x+r>-a.half[i]-.4 and y+b<a.tall[i]+.5 and y+t>-.5)
            summary['frames']+=len(a)
            summary['warning_frames']+=int(pred.sum())
            for i in np.where(a.harm>0)[0]:
                summary['all_hits']+=1
                sel=slice(max(i-11,0),i-2)
                warned=pred[sel].any()
                summary['warned']+=int(warned)
                if (a.right> a.left)[max(i-2,0):i+2].any():
                    summary['sweep_hits']+=1
                    summary['sweep_warned']+=int(warned)
    return dict(summary)
def main():
    p=argparse.ArgumentParser()
    p.add_argument('root',type=Path);p.add_argument('dest',type=Path)
    p.add_argument('--train',nargs='+',required=True);p.add_argument('--test',nargs='*',default=[])
    p.add_argument('--practice-root',type=Path);p.add_argument('--drills',nargs='*',default=[])
    p.add_argument('--contacts',action='store_true')
    p.add_argument('--probe-eval',nargs='*',default=[])
    a=p.parse_args();a.dest.mkdir(exist_ok=True,parents=True)
    assert not set(a.train)&set(a.test)
    train_seeds=set()
    for name in a.train+a.test:
        result=json.loads((a.root/name/'result.json').read_text(encoding='utf8'))
        if result.get('kind') not in ('dev','probe'):raise ValueError('exclude scored trials')
        seed=result['request']['seed']
        if name in a.train:
            train_seeds.add(seed)
        elif seed in train_seeds:raise ValueError('test seed is also a training seed')
        if result['status']=='error' or not (result['isolated'] and result['safety']['save_unchanged']):raise ValueError('invalid session')
    extra=[];drill_info={}
    if a.drills and a.practice_root is None:raise ValueError('missing practice folder')
    for name in a.drills:
        path=a.practice_root/name
        p=json.loads((path/'practice.json').read_text(encoding='utf8'))
        assert p['practice'] and not p['counted'] and p['closed'] and p['removed'] and p['matched'] and p['save_unchanged']
        ref=json.loads((a.root/p['source']/'result.json').read_text(encoding='utf8'))
        if ref.get('kind')!='dev' or ref['trace']!=p['trace']:raise ValueError('invalid equipment provenance')
        used_seeds={p['request']['seed'],ref['request']['seed']}
        if any(json.loads((a.root/key/'result.json').read_text(encoding='utf8'))['request']['seed'] in used_seeds for key in a.test):
            raise ValueError('practice and validation overlap')
        train_seeds.update(used_seeds);extra.append(path)
        drill_info[name]=dict(kit=p['source'],start=p['request']['chapter'],seed=p['request']['seed'],engine=p['engine'])
    table=train([a.root/name for name in a.train]+extra,a.contacts)
    probe_summary={}
    for name in a.probe_eval:
        path=a.practice_root/name
        v=json.loads((path/'practice.json').read_text(encoding='utf8'))
        if not v.get('matched') or v['request']['seed'] in train_seeds:raise ValueError('practice holdout mismatch')
        probe_summary[name]=dict(kit=v['source'],seed=v['request']['seed'],diagnostic=assess(table,[path]))
    report=dict(train=a.train,practice_only=drill_info,impact_observations=a.contacts,extra_probes=probe_summary,train_seeds=sorted(train_seeds),test=a.test,templates=len(table),evaluation=assess(table,[a.root/name for name in a.test]))
    print(json.dumps(report))
    (a.dest/'anticipation.json').write_text(json.dumps(dict(keys=[r['key'] for r in table],values=[x for r in table for x in r['v']]),separators=(',',':'),allow_nan=False),encoding='utf8')
    (a.dest/'anticipation_fit.json').write_text(json.dumps(report,indent=1),encoding='utf8')
if __name__=='__main__':main()
