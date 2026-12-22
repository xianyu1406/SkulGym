"""Secondary safety checks. Inspect actual switches and cold-to-active boundaries."""
from collections import Counter
from engine_run import *
from block_review import interval
from menu_review import one
from load_review import counters
from time_review import Trace,table
import numpy as np

def clockcheck(folder):
    q=one(folder)
    marks=q['checkpoints']
    meta=read(folder/'manifest.json')['options']
    slot=folder/'slot01'
    path=slot/'launch.tsv'
    import csv
    with path.open(encoding='utf-8-sig')as f:
        events={r['event']:r for r in csv.DictReader(f,delimiter='\t') if r['event']!='update'}
    if q['condition']=='bounded':
        first=events['fixed-interval'];last=events['reverted-at-limit']
        must(int(first['capture'])==60 and int(events['title']['capture'])==0,'title interval release')
        q['first_fixed']=int(first['fixed']);q['last_fixed']=int(last['fixed'])
        must(q['first_fixed']>=int(q['begin'])and q['last_fixed']-q['first_fixed']<=int(q['end'])-int(q['begin'])+3,'bound')
    else:
        must(q['condition']=='passive'and 'fixed-interval'not in events,'baseline changed')
    prompt=events['prompt']
    q['at_prompt']=int(prompt['fixed'])
    q['order']=[m[0]for m in marks]
    q['fingerprint']=sha(path)
    return q

def gc_check(folder):
    slot=folder/'slot01'
    q=table(slot/'collector-000.tsv')
    opt=read(folder/'manifest.json')['options']
    must(q['previous']==3000000==q['restored']and q['requested']==q['observed']==int(opt['extra']['LAB_SLICE_NS']),'collector not restored')
    t=Trace(slot);c=counters(slot,t.facts(),0)
    delay=np.diff(t('stamp'))*1000/t.frequency
    cycle_index=np.flatnonzero(np.diff(t('gc0'))>0)
    mask=delay[cycle_index]
    q.update(cycles=len(cycle_index),coincident_frame_ms=summary(mask.tolist()),coincident_frame_fraction=float(mask.sum()/delay.sum()),
             spikes_gt5=int((delay>5).sum()),spikes_per_10k=int((delay>5).sum())*10000./len(delay),
             peak_gc=c['counters']['GC Used Memory']['peak']/1048576,
             retained_gc=c['counters']['GC Reserved Memory']['peak']/1048576,system=c['counters']['System Used Memory']['peak']/1048576,
             scan=sha(slot/'collector-000.tsv'))
    return q

def worker_check(folder):
    slot=folder/'slot01'
    t=Trace(slot);q=table(slot/'worker-000.tsv')
    want=int(t.spec['options']['extra']['LAB_WORK_QUEUE'])
    must(q['launch']==q['restored']==1 and q['requested']==q['last']==t.layout['workers']==want,'queue')
    must(q['checks']==1+math.ceil(t.num/240),'queue probe coverage')
    return dict(observed=q['last'],samples=q['checks'],frames=t.num,probe=sha(slot/'worker-000.tsv'))
def audit(name,out,mode):
    e=envroot('SKUL_EVIDENCE');spec=read(e/'work'/(slug(name)+'.json'))
    data=[];panels=[]
    must(mode in ('gc','boot','queue'),'diagnostic')
    measure=['peak_gc','retained_gc','system']if mode=='gc'else['startup','cpu_at_ready','engine_before_ready']
    if mode=='queue':measure=[]
    for i,block in enumerate(spec['blocks']):
        found={}
        for arm in block['order']:
            key=name+'_'+str(i+1).zfill(2)+arm
            result={'gc':gc_check,'boot':clockcheck,'queue':worker_check}[mode](e/'实验'/key)
            data.append(dict(result,case=block['case'],arm=arm,key=key))
            found[arm]=result
        ratios={f:math.sqrt(found['b1'][f]*found['b2'][f]/found['a1'][f]/found['a2'][f])for f in measure}
        q=dict(case=block['case'],ratios=ratios)
        if mode=='boot':
            q['same_scene_events']=all(found['a1']['order']==r['order']for r in found.values())
            q['equal_physics']=len(set((r['fixed_before_ready'],r['at_prompt'])for r in found.values()))==1
        panels.append(q)
    results={f:interval([v['ratios'][f]for v in panels]) for f in measure}
    p=e/'核验'/slug(out);p.mkdir()
    save(p/'switches.json',dict(switch=mode,panels=panels,estimates=results,records=data,code=sha(Path(__file__))))
    if mode=='boot':
        for arm in ('a','b'):
            rows=[v for v in data if v['arm'][0]==arm]
            print(arm,Counter((v['at_prompt'],v['fixed_before_ready'])for v in rows))
    print('PASS intervention measurement',len(data),results)
if __name__=='__main__':audit(*sys.argv[1:4])
