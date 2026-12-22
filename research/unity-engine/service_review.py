"""Check hot and cold sampling, long-horizon workload and process scaling.

The scored unit is a real input followed by a completed game tick. Ended
trajectories contribute only their realized length. Delay includes IPC pauses.
"""
from __future__ import annotations
import csv,statistics,itertools
from collections import Counter,defaultdict
from time_review import *
from contact_review import proof
from engine_run import envroot
def quant(x):
    return distribution(np.asarray(x,dtype='<f8')) if len(x)else None

def trend(values):
    if len(values)<2:return {}
    y=np.array(values,dtype='f8')
    x=y[:,0]-y[0,0]
    if x[-1]<=0:return {}
    width=max(1,min(len(x)//3,int((x<=60).sum())))
    return dict(seconds=x[-1],first_60=float(np.median(y[:width,1])),last_60=float(np.median(y[-width:,1])),
         slope_per_minute=float(np.polyfit(x,y[:,1],1)[0]*60),range=[float(np.min(y[:,1])),float(np.max(y[:,1]))])
def footprints(path,slots):
    lanes=defaultdict(list);active=defaultdict(list);uss=defaultdict(list)
    total=[];all_busy=[];occupancy=Counter();watch_min={};time_windows=[]
    for row in readrows(path):
        t=row['at'];ps=row['processes'];private=0
        occupancy[len(ps)]+=1
        for k,p in ps.items():
            private+=p['private']
            lanes[k].append((t,p['private']))
            if p['phase'].count('/')>=2 or p['phase']=='active':active[k].append((t,p['private']))
            if 'uss'in p:uss[k].append((t,p['uss'],p['resident'],p['shareable']))
        for key in ('free','system_disk','available','gpu_free'):watch_min[key]=min(watch_min.get(key,float('inf')),row[key])
        if len(ps)==slots:
            total.append((t,private))
            if all(p['phase'].count('/')>=2 or p['phase']=='active'for p in ps.values()):all_busy.append(row['cpu'])
    return dict(occupancy=dict(occupancy),minima=watch_min,aggregate=trend(total),host_cpu_busy=quant(all_busy),
       active={k:trend(v) for k,v in active.items()},uss={k:dict(samples=len(v),unique=quant([q[1]for q in v]),
          rss=quant([q[2]for q in v]),shareable=quant([q[3]for q in v]))for k,v in uss.items()})
def window(row):
    start=row.get('monotone_begin',row['begun']);end=row.get('monotone_end',row['finished'])
    return start,end
def service(d):
    packet=result(d);m=read(d/'timing.json');opts=read(d/'manifest.json')['options']
    slots=opts['slots'];lanes=m['records']
    must(len(lanes)==slots and all(len(v['records'])==opts['repeats']for v in lanes),'incomplete cohort')
    checked=0
    all_intervals=[];records=[];cb_count=0;full_time=0.;n_inputs=0
    lookup=Counter();cover=Counter();maxmemory=0;boot=[];step_counts=[];activewindow=[]
    for lane in lanes:
        a=int(lane['slot']);home=d/('slot%02d'%a)
        initial=None;reference=None
        boot.append(read(home/'ready.json')['startup'])
        for j,item in enumerate(lane['records']):
            t=Trace(home,j);f=t.facts();must(item==t.end,'result index')
            cb=table(home/('callbacks-%03d.tsv'%j));stats=table(home/('query-outcome-%03d.tsv'%j));pool=table(home/('sentinel-%03d.tsv'%j))
            if opts['extra'].get('LAB_CALLBACKS')=='1':
                must(proof(home,j)['complete']and cb['callbacks']==t.num,'frame end gaps')
                cb_count+=cb['callbacks']
            for o,k in ((stats,'query'),(pool,'pool')):
                for x in ('sampled','used','faults','nativeAfter'):lookup[k+'_'+x]+=o.get(x,0)
            keys=f['checks']
            must(not any(keys[k]for k in ('gaps','unread','bind_errors','held_errors','sensor_errors','game_time_errors')),'invalid frames')
            if opts['mode']=='auto':
                folder=home/('sample-%03d'%j)if opts['extra'].get('LAB_WARM')=='1'else home
                tapetest(t,folder/'actions.bin')
            elif opts['mode']!='auto':
                tape=opts.get('tape')
                if tape and tape['bytes']==t.num*4:must(tape['sha']==f['tape'],'source')
            if opts['extra'].get('LAB_WARM')=='1':
                source=home/('sample-%03d'%j)
                proofs=read(t.folder/'evidence.json')['files']
                must(all(sha(source/k)==v for k,v in proofs.items()),'episode file drift')
                tapetest(t,source/'actions.bin')
            entry=read(t.folder/'entry.json')
            if initial is None:initial=entry;reference=t
            fields='chapter stage path node room map seed difficulty traits tech unlocked rookie hp maxHp items kills bossKills gold bones darkQuartz skull nextSkull'.split()
            must(all(initial.get(k)==entry.get(k)for k in fields),'hot entry changed')
            pairs=paired(reference,t)if j else None
            intervals=np.diff(t('stamp'))*1e6/t.frequency
            all_intervals.append(intervals);checked+=1;n_inputs+=f['frames']
            cover[f['end']]+=1;full_time+=f['timing']['ingame_s']
            step_counts.append(keys['fixed_steps'])
            activewindow.append((window(item),a))
            rec=dict(slot=a,seq=j,frames=t.num,episode_s=item['wall'],rate=item['rate'],start=window(item)[0],stop=window(item)[1],
                nominal=item['x60'],logic_s=f['timing']['ingame_s'],cpu=f['cpu'],private=item['end_memory']['private'],
                reset_s=f['reset'],terminal=f['end'],checks=keys,callback=cb,latency=f['timing']['interval'],gc=f.get('gc'),
                query=stats,index=pool,first_state=pairs['observations']['first']if pairs else None,
                commands_equal=pairs['commands']['mask']['changed']==0 if pairs else True,tape=f.get('tape'),endpoint=item['endpoint'])
            records.append(rec)
    must(n_inputs==m['frames']==packet['frames'],'denominator')
    active_cpu=sum(v['cpu']for v in records);reset_cost=sum(v['reset_s']for v in records)
    edges=sorted([(s,1)for(s,r),a in activewindow]+[(r,-1)for(s,r),a in activewindow])
    total=0;windows=Counter();last=edges[0][0]
    for tick,increase in edges:
        windows[total]+=tick-last;total+=increase;last=tick
    common=windows[slots];duration=sum(windows.values())
    must(math.isclose(duration,m['interval'],abs_tol=1e-4),'wall span')
    ticks=np.concatenate(all_intervals)
    f=footprints(d/'resources.jsonl',slots)
    summary0=dict(study=d.name,slots=slots,workers=opts['threads']or'default',case=opts['case'],mode=opts['mode'],build=opts['build'],
        timer='monotonic'if 'monotone_begin'in lanes[0]['records'][0]else'legacy_wall',controlled_inputs=n_inputs,sampled_intervals=len(ticks),fixed_steps=sum(step_counts),episodes=checked,wall_active=duration,
        effective_active_hz=n_inputs/duration,logic_speed=full_time/duration,nominal_speed=n_inputs/60/duration,aggregate_cpu=active_cpu,
        active_cpu_10k=active_cpu*10000/n_inputs,window_by_lanes=dict(windows),overlap_fraction=common/duration,
        inclusive_hz=packet['cold_rate'],wall_inclusive=packet['wall'],boot_s=quant(boot),pacing_us=quant(ticks),
        reset_s=quant([q['reset_s']for q in records]),total_reset_s=reset_cost,callback_count=cb_count,terminals=dict(cover),sentinels=dict(lookup),
        intake_discrepancies=sum(v['first_state']is not None for v in records),resources=packet['resource'],footprint=f,
        programs=[read(d/('slot%02d'%r['slot'])/'admission.json')['dll']for r in lanes])
    return summary0,records

def analyze(tag,tests):
    e=envroot('SKUL_EVIDENCE')
    series=[];episodes={}
    for name in tests:
        q,raw=service(e/'实验'/slug(name));series.append(q);episodes[name]=raw
        print(name,q['controlled_inputs'],round(q['effective_active_hz'],1),round(q['inclusive_hz'],1),round(q['overlap_fraction'],3),q['intake_discrepancies'],q['sentinels'])
    p=e/'核验'/slug(tag);p.mkdir()
    save(p/'services.json',series);save(p/'episodes.json',episodes)
    print('PASS resource and tick coverage',sum(s['controlled_inputs']for s in series))

if __name__=='__main__':analyze(sys.argv[1],sys.argv[2:])
