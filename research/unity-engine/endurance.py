"""Long-session checkpoint audit. Never infer a failure probability from a single soak."""
from __future__ import annotations
from service_review import *
from engine_run import read,save,envroot,slug
from collections import defaultdict,Counter

def robust(values):
    y=np.asarray(values,dtype=np.float64)
    if len(y)<4:return None
    slopes=[(float(y[j])-float(y[i]))/(j-i)for i in range(len(y))for j in range(i+1,len(y))]
    return float(statistics.median(slopes))

def memory_summary(file,lanes):
    begin=None;prior=None;gaps=[];levels=defaultdict(lambda:defaultdict(list));warnings=Counter();cpu=[];lost=0
    for v in readrows(file):
        now=v['at']
        if begin is None:begin=now
        if prior is not None:gaps.append(v.get('sample_interval',now-prior))
        prior=now
        for key in v.get('early',[]):warnings[key]+=1
        for slot,row in v['processes'].items():levels[slot][int((now-begin)//60)].append(row['private'])
        if len(v['processes'])==lanes:cpu.append(v['cpu'])
    means={}
    for lane,series in levels.items():
        keys=sorted(series)
        peaks=[max(series[k])for k in keys];medians=[float(statistics.median(series[k]))for k in keys]
        loaded=[m for i,m in enumerate(medians)if keys[i]>=5 and i+1<len(keys)]
        means[lane]=dict(minutes=keys,per_minute_peaks=peaks,per_minute_medians=medians,
             after_warmup_mib_min=robust(loaded),tail_mib_min=robust(loaded[-12:]),stable_sample_minutes=len(loaded))
    return dict(span_s=prior-begin,window=means,gaps_s=quant(gaps),all_lanes_cpu=quant(cpu),early=dict(warnings))
def analyze(name,out):
    e=envroot('SKUL_EVIDENCE');d=e/'实验'/slug(name)
    q,raw=service(d);obs=memory_summary(d/'resources.jsonl',q['slots'])
    must(not obs['early']and obs['gaps_s']['maximum']<=2.,'telemetry coverage')
    must(q['callback_count']==q['controlled_inputs'],'callback coverage')
    must(not any(v for k,v in q['sentinels'].items()if k.endswith('faults')),'query fallback')
    begin=min(v['start']for v in raw)
    length=q['wall_active'];bins=int(math.ceil(length/60));seen=np.zeros(bins,dtype=np.int64)
    callbacks=Counter();scenes=Counter();stages=Counter();reports=[]
    for record in raw:
        p=d/('slot%02d'%record['slot']);j=record['seq'];t=Trace(p,j)
        times=record['start']-begin+t('endstamp')/t.frequency
        must(np.all(np.diff(times)>0)and times[0]>=0 and times[-1]<=length+.1,'period accounting')
        index=np.minimum(bins-1,np.floor(times/60).astype('i8'))
        seen+=np.bincount(index,minlength=bins)
        entry=read(t.folder/'entry.json');changes=t.end['rooms']
        for at,number,chapter,level in changes:
            scenes[chapter]+=1
        stages[t.latest['chapter']]+=1;callbacks[t.end['terminal']]+=1
        reports.append(dict(index=j,lane=record['slot'],inputs=t.num,first_chapter=entry['chapter'],last_chapter=t.latest['chapter'],
                      rooms_observed=len(changes),last_room=t.latest['room'],kills=t.latest['kills'],bosses=t.latest['bossKills'],
                      active=round(t.end['wall'],4),throughput=round(t.end['rate'],1),heap=record.get('gc')))
    must(int(seen.sum())==q['controlled_inputs'],'missing time bin')
    rates=[float(v/min(60,length-i*60))for i,v in enumerate(seen)]
    windows=[dict(minute=i+1,inputs=int(n),seconds=min(60,length-60*i),rate=round(rates[i],2))for i,n in enumerate(seen)]
    complete=rates[:-1] if windows[-1]['seconds']<59.99 else rates
    folder=e/'核验'/slug(out);folder.mkdir()
    save(folder/'services.json',[q]);save(folder/'episodes.json',reports)
    save(folder/'endurance.json',dict(study=name,code=sha(Path(__file__)),series=windows,full_minute_rate=quant(complete),
       timing_note='Frame bins use per-session monotonic origin plus in-engine completion offsets. Resource bins use the supervisor time axis. They are not row-by-row simultaneous.',
       host=obs,terminal_counts=callbacks,ending_chapters=stages,sampled_scene_changes=scenes))
    print('PASS long session',name,q['controlled_inputs'],round(length,1),round(q['effective_active_hz'],1),
           'private',q['resources']['peak_private'],'slope',[v['after_warmup_mib_min']for v in obs['window'].values()])
if __name__=='__main__':analyze(*sys.argv[1:3])
