"""Test floating-point explanations for native double-press flags without touching game code.
One-row metadata comes from the actual clock boundary, not a refitted offset.
"""
from engine_run import *
from time_review import table,Trace
from collections import Counter,defaultdict
import numpy as np

def timestamp_variants(z,start):
    tick=z.astype('<f4');origin=np.float32(start);frac=np.float32(1/60.)
    return dict(step_first=origin+tick/np.float32(60),
        multiply_first=origin+tick*frac,
        round_end=np.float32(float(origin)+tick.astype('d')/60.),
        multiply_wide=np.float32(float(origin)+tick.astype('d')*float(frac)),
        shift_before=origin+(tick-np.float32(1))/np.float32(60),
        shift_after=origin+(tick+np.float32(1))/np.float32(60))
def episode(t):
    meta=t.slot/('epoch-'+t.folder.name[1:]+'.tsv')
    value=table(meta);origin=float(value['unscaledStart'])
    must(int(value['frames'])==t.num and t.spec['options']['extra']['LAB_CLOCK']=='simulation','time scope')
    mask=t('pressed').astype('<i4');doubles=t('inputDouble').astype('<i4')
    conflicts=Counter();notes=[];totals=Counter()
    for k in range(18):
        at=np.flatnonzero(mask&(1<<k))
        if len(at)<2:continue
        target=(doubles[at[1:]]&(1<<k))!=0
        ticks=np.diff(at);times=timestamp_variants(at,origin)
        conflict={}
        for model,v in times.items():
            bad=(np.diff(v)<np.float32(.5))!=target
            conflicts[model]+=int(bad.sum());conflict[model]=bad
        regular=ticks<30
        conflicts['integer_ticks']+=int(np.sum(regular!=target))
        totals['all']+=len(target);totals['exactly_30']+=int(np.sum(ticks==30))
        totals['thirty_as_double']+=int(np.sum(target&(ticks==30)))
        totals['off_boundary']+=int(np.sum((regular!=target)&(ticks!=30)))
        for j in np.flatnonzero(conflict['step_first']|conflict['round_end']):
            a,b=map(int,at[j:j+2]);lo=times['step_first'][j];hi=times['step_first'][j+1]
            notes.append(dict(bit=k,first=a,second=b,ticks=b-a,reported=bool(target[j]),same_room=bool(t('room')[a]==t('room')[b]),
              cleared=int(np.sum(t('inputClear')[a:b+1]!=0)),cross_power=bool(np.frexp(lo)[1]!=np.frexp(hi)[1]),
              times=[float(lo),float(hi)],delta={model:float(np.diff(z[j:j+2])[0])for model,z in times.items()}))
    return dict(origin=origin,epoch=sha(meta),meter=sha(t.slot/('meter-'+t.folder.name[1:]+'.f64')),total=totals,conflicts=conflicts,rows=notes)
def review(key,probe,output):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/slug(key)/'rotations.json';source=read(p);parts=defaultdict(list)
    for row in source['series']:
        for i in range(row['clients']):
            h=e/'实验'/row['label']/('slot%02d'%(i+1))
            pre='discovery'if any(v.get('slot')==i+1 and v.get('issues',{}).get('within')for v in row['clock_health']['failures'])else'other_fresh'
            parts[pre].append((h,0))
    previous=read(e/'work'/(slug(probe)+'.json'))
    for item in previous['jobs']:
        h=e/'实验'/item[0]
        cfg=read(h/'manifest.json')['options']
        for j in range(cfg['repeats']):
            for i in range(cfg['slots']):parts['reused'].append((h/('slot%02d'%(i+1)),j))
    observed={}
    for group,pairs in parts.items():
        flags=Counter();count=Counter();data=[]
        for h,i in pairs:
            q=episode(Trace(h,i));flags.update(q['conflicts']);count.update(q['total'])
            q.update(tag=h.parent.name,slot=h.name,index=i);data.append(q)
        observed[group]=dict(total=count,conflicts=flags,episodes=data)
        print(group,len(data),dict(count),dict(flags),flush=True)
    save(e/'核验'/(slug(output)+'.json'),dict(analysis=sha(Path(__file__)),first_source=sha(p),groups=observed,
          scope='Exploratory arithmetic sensitivity only. The two episodes chosen by the old discrepancy are not independent validation. The first press of each key in each episode is excluded. Do not overwrite earlier failures.'))
if __name__=='__main__':review(*sys.argv[1:4])
