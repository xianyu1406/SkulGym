"""Account for every finite attempt once, including aborted entry and rejected branches."""
from __future__ import annotations
import datetime,time,sys,os,json,csv,math,hashlib,statistics,collections,shutil
from pathlib import Path
from engine_run import read,save,must,sha,stamp,envroot,slug
def meters(file):
    low={};high={};per={};first=None;last=0;alltime=collections.Counter();alerts=collections.Counter();n=0;aggregate=0;cpu=[]
    for line in file.open('rb'):
        row=json.loads(line);n+=1
        if first is None:first=row
        for k in ('free','system_disk','gpu_free','available','page_total'):
            low[k]=min(row[k],low.get(k,math.inf))
        for k in ('committed','gpu_used','page_total','page_used'):high[k]=max(row[k],high.get(k,-1))
        cpu.append(row['cpu'])
        if row['pressure']:alerts.update(row['pressure'])
        a=sum(p['private']for p in row['processes'].values())
        aggregate=max(aggregate,a)
        for key,p in row['processes'].items():
            q=per.setdefault(key,dict(private=0,working=0,cpu=0,threads=0,trend_max=None,phase=None))
            for name,raw in [('private','peak_private'),('working','peak_rss'),('cpu','cpu'),('threads','threads')]:
                if q[name]<p[raw]:
                    q[name]=p[raw]
                    if name=='private':q['phase']=p['phase']
            if 'trend'in p and (q['trend_max']is None or q['trend_max']<p['trend']):q['trend_max']=p['trend']
        last=row['at']
    return dict(low=low,high=high,samples=n,peers=per,summed_private=aggregate,pressure=dict(alerts),
         cpu=sum(v['cpu']for v in per.values()),host_cpu_mean=statistics.mean(cpu)if cpu else None,
         page_delta=high['page_total']-first['page_total']if first else None,monitor_span=last-first['at']if first else None)

def inspect_run(d):
    m=read(d/'manifest.json')if(d/'manifest.json').exists()else {}
    s=read(d/'safety.json');l=read(d/'preflight.json')if(d/'preflight.json').exists()else dict(utc=m.get('start',s['utc']),slots_requested=0,driver=m.get('driver'),design=None,monitor=None,baseline=None,denied=['early shutdown'])
    must(s['resources']==sha(d/'resources.jsonl'),'changed samples '+d.name)
    q=meters(d/'resources.jsonl');opts=m.get('options',{})
    status='incomplete';frames=0;rate=None;seconds=None;closed=0;admissions=0
    if (d/'timing.json').is_file():
        t=read(d/'timing.json');frames=t['frames'];rate=t['rate'];seconds=t['interval'];status='completed'
    elif (d/'branches.json').is_file():
        t=read(d/'branches.json')
        frames=sum(v['end']for v in t['coverage']);status='gated'
    elif (d/'micro.json').is_file():
        t=read(d/'micro.json');frames=t['frames'];rate=t['active_throughput'];seconds=t['active'];status='scratch'
    elif (d/'checkpoint.json').is_file():
        t=read(d/'checkpoint.json');frames=t['frames'];seconds=t['seconds'];rate=frames/seconds;status='native'
    elif not m:status='preflight'
    elif l.get('denied'):status='denied'
    for lane in d.glob('slot*'):
        if (lane/'ready.json').exists():admissions+=1
        if not (lane/'exit.json').exists():continue
        info=read(lane/'exit.json')
        if info['exited']and info['removed']and info['profile_same']and not info['forced'] and info['code']==0 and not info['error']:closed+=1
    safe=s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged']and admissions==closed==s['admissions']
    active=any((d/z).exists() for z in ['timing.json','micro.json','branches.json'])
    if not safe or s['faults']:
        if active:status='quarantine'
    facts=dict(tag=d.name,started=l['utc'],finished=s['utc'],status=status,closed=closed,admissions=s['admissions'],
         mode=opts.get('mode'),case=opts.get('case'),build=opts.get('build'),jobs=opts.get('threads'),slots=opts.get('slots',l['slots_requested']),
         driver=l['driver'],monitor=l['monitor'],design=l['design'],preset=l['baseline'],safety=sha(d/'safety.json'),guard_pass=safe,
         elapsed=s['elapsed'],frames=frames,rate=rate,active_seconds=seconds,cpu_low=q['cpu'],system_disk=q['low'].get('system_disk'),
         virtual_available=q['low'].get('available'),physical_free=q['low'].get('free'),gpu_free=q['low'].get('gpu_free'),
         page_increase=q['page_delta'],page_used=q['high'].get('page_used'),gpu_used=q['high'].get('gpu_used'),
         peak_private=max([v['private']for v in q['peers'].values()]or[0]),concurrent_obs=q['summed_private'],resource_digest=s['resources'],
         pressure='|'.join(q['pressure']),alerts=len(s['faults']),host_load=q['host_cpu_mean'],memory_samples=q['samples'])
    return facts,q
def inventory(root,label):
    folder=root/'成本'/slug(label);folder.mkdir(parents=True,exist_ok=False)
    trials=root/'实验';cache=root/'成本/attempts-02';cache.mkdir(exist_ok=True)
    t=time.perf_counter();beg=stamp()
    closed=[d for d in trials.iterdir() if d.is_dir()and(d/'safety.json').is_file()]
    waiting=sorted(p.name for p in trials.iterdir() if p.is_dir()and not(p/'safety.json').exists())
    rows=[];manifest={}
    for d in sorted(closed):
        data=cache/(d.name+'.json')
        if not data.exists():
            row,detail=inspect_run(d)
            save(data,dict(row=row,meter=detail,source=sha(Path(__file__))))
        q=read(data);row=q['row']
        must(row['safety']==sha(d/'safety.json')and row['resource_digest']==sha(d/'resources.jsonl') and q['source']==sha(Path(__file__)),'cache change')
        rows.append(row);manifest[d.name]=sha(data)
    rows.sort(key=lambda q:q['started'])
    with (folder/'attempts.csv').open('x',encoding='utf-8-sig',newline='')as f:
        c=csv.DictWriter(f,fieldnames=list(rows[0]));c.writeheader();c.writerows(rows)
    run=[q for q in rows if q['admissions']>0]
    good=[q for q in rows if q['status']in ('completed','gated','scratch','native')]
    summary=dict(archived=beg,active_at_open=waiting,closed=len(closed),counter=dict(collections.Counter(q['status']for q in rows)),
        failed=[q['tag']for q in rows if q['status']in ('incomplete','denied','quarantine')],admitted=sum(q['admissions']for q in rows),
        clean_exits=sum(q['closed']for q in rows),unsafe=[q['tag']for q in rows if not q['guard_pass']],submitted_hours=sum(q['elapsed']for q in run)/3600,
        cpu_hours_lower=sum(q['cpu_low']for q in run)/3600,verified_timed_runs=len(good),measured_frames=sum(q['frames']for q in good),
        low={k:min([q[k]for q in run if q[k]!=None]or[None])for k in ('physical_free','virtual_available','system_disk','gpu_free')},
        high={k:max([q[k]for q in run if q[k]!=None]or[None])for k in ('peak_private','concurrent_obs','page_increase','page_used','gpu_used','host_load')},
        pressure={q['tag']:q['pressure']for q in rows if q['pressure']},accounting_seconds=time.perf_counter()-t,table=sha(folder/'attempts.csv'),
        limitations=['The game processes and their startup/reset/shutdown are included. Sampling every ~250 ms can miss peaks. CPU is a lower bound. All repeated starts share workloads.',
           'Not all fixtures are full gameplay. Attempts are charged even if ineligible. Never add numbers across cumulative snapshots.',
           'Does not measure electricity, hardware depreciation, game license, background host CPU attributable to other programs, or all offline development effort.'])
    save(folder/'index.json',manifest);save(folder/'summary.json',summary)
    print('PASS attempted',len(rows),'clean',summary['clean_exits'],'active',waiting,'uncertain',summary['failed'],'unsafe',summary['unsafe'])
if __name__=='__main__':inventory(envroot('SKUL_EVIDENCE'),sys.argv[1])
