"""Cohort-level denominator and resource reconstruction, independent of any action generator."""
from pathlib import Path
import math,json,statistics,sys
from collections import defaultdict
from cohort_contract import Segment,combine

def ensure(v,why):
    if not v:raise ValueError(why)
def reconstruct(trials):
    seen=set();base=None;series=defaultdict(list);ids=set()
    for a in trials:
        profile=a['load'];width=a['width']
        if base is None:base=profile
        ensure(profile==base and a['trial']not in ids,'profile or key change')
        ids.add(a['trial']);parts=[]
        for lane in a['lanes']:
            key=lane['digest']
            ensure(key not in seen,'same evidence twice');seen.add(key)
            ensure(lane['callback']==lane['n']==profile['inputs']and lane['steps']==profile['fixed'] and
                   lane['no_ai']and lane['actions']==profile['actions'] and lane['terminal']=='budget','engine exposure')
            ensure(lane['entry']>=0 and lane['cpu']>=0,'time')
            parts.append(Segment(lane['slot'],lane['entry'],lane['exit'],lane['n'],0,lane['terminal']))
        ensure(len(parts)==width and min(p.start for p in parts)==0 and a['aligned'],'common group')
        measured=combine(parts,expected_width=width,inclusive=a['inclusive'],dispatch=a['dispatch'])
        ensure(math.isclose(a['active'],measured['active'],abs_tol=1.e-7)and math.isclose(a['overlap'],measured['overlap'],abs_tol=1.e-7),'duration')
        ensure(a['commit']>=4352 and a['free']>=6144 and a['disk']>=12288 and a['gpu']>=1536 and
               a['page_growth']==0 and a['warnings']==0,'resource checks')
        series[width].append(dict(a,frames=measured['controls'],occupied=sum(k*dt for k,dt in enumerate(measured['occupancy'])),
                  all_live=measured['occupancy'][-1],rate=measured['control_hz'],cpu=sum(p['cpu']for p in a['lanes'])))
    ensure(series,'empty study')
    out={}
    for n,g in sorted(series.items()):
        def total(k):return sum(a[k]for a in g)
        def low(k):return min(a[k]for a in g)
        def high(k):return max(a[k]for a in g)
        def med(k):return statistics.median(a[k]for a in g)
        count=total('frames');duration=total('active');inclusive=total('inclusive')
        x=out[str(n)]=dict(width=n,batches=len(g),clients=len(g)*n,frames=count,active_s=duration,start_stop_s=inclusive,
           dispatch_s=total('dispatch'),active_hz=count/duration,cold_hz=count/inclusive,including_wrapper=count/total('dispatch'),
           min_hz=low('rate'),max_hz=high('rate'),all_active=total('all_live')/duration,
           per_active_client=count/total('occupied'),mean_concurrency=total('occupied')/duration,
           init_fraction=total('ready')/inclusive,first_to_last_ready_s=med('ready'),cpu10k=10000*total('cpu')/count,
           private_high=high('private'),group_private=high('sum_private'),free_min=low('free'),commit_min=low('commit'),
           disk_min=low('disk'),gpu_min=low('gpu'),p95=med('p95'),p99=med('p99'))
        ensure(math.isclose(x['per_active_client']*x['mean_concurrency'],x['active_hz']),'aggregation')
        if '1'in out:
            x['active_efficiency']=x['active_hz']/(n*out['1']['active_hz'])
            x['cold_efficiency']=x['cold_hz']/(n*out['1']['cold_hz'])
    return out

def build(names,dest,case='tree',kind='pureclock26',depth=1):
    from engine_sets import envroot,read,sha,save,condition,signature,slug
    e=envroot('SKUL_EVIDENCE');expected=signature(condition(case,build=kind,depth=depth));runs=[];sources=[]
    for study_index,name in enumerate(names):
        path=e/'核验'/(slug(name)+'_report.json');group=read(path);f=e/'work'/(name+'.json')
        ensure(group['protocol']==sha(f),'plan')
        plan=read(f);sources.append(sha(path))
        for seq,v in enumerate(group['runs']):
            if v['signature']!=expected:continue
            ensure(next(x['comparable']for x in group['groups']if x['signature']==expected and x['slots']==v['width']),'unmatched work')
            d=e/'实验'/v['label'];meta=read(d/'manifest.json');rows=read(d/'timing.json')['records']
            guard=read(d/'safety.json');folder=f.parent/(name+'-receipts');g=folder/(v['label']+'.verified.json')
            ensure(sha(g)==v['sha']and meta['protocol']==sha(f)and guard['save_unchanged']and guard['original_binaries_unchanged']and
                not guard['faults']and guard['no_clients']and sha(d/'resources.jsonl')==guard['resources'],'closure')
            record=read(g);m=record['results']
            ensure(m==v['measurements']and m['finished']and all(x['equivalent']for x in record.get('against_reference',record.get('checks',[])))and
                 len(record.get('against_reference',record.get('checks',[])))==v['width'],'reference')
            origin=min(x['records'][0]['monotone_begin']for x in rows)
            slots=[]
            for row in rows:
                j=row['slot'];x=row['records'][0];y=m['lanes'][j-1];h=d/('slot%02d'%j)
                ensure(x==read(h/'e000/result.json')and y['meter']==sha(h/'meter-000.f64')and y['callback']==sha(h/'callbacks-000.tsv')and
                    y['frames']==x['frames']and y['zero_ai']and not any(y['detail_us'][k]for k in ('observe','decide','record')),'lane')
                cb=(h/'callbacks-000.tsv').read_text(encoding='utf-8-sig').splitlines()
                count=int(dict(zip(cb[0].split('\t'),cb[1].split('\t')))['callbacks'])
                slots.append(dict(slot=j,entry=x['monotone_begin']-origin,exit=x['monotone_end']-origin,n=y['frames'],cpu=y['cpu'],
                     digest=y['meter'],actions=y['masks'],steps=y['physics'],callback=count,no_ai=y['zero_ai'],terminal=y['terminal']))
            r=m['reserve']
            runs.append(dict(trial=v['sha'],study=study_index,order=seq,width=v['width'],lanes=slots,active=m['active'],inclusive=m['inclusive'],
                 dispatch=record.get('launch_s',record.get('elapsed')),ready=record.get('setup',record.get('launch'))['measured_launch_s'],
                 overlap=m['overlap'],p95=m['p95'],p99=m['p99'],private=m['peak'],sum_private=m['aggregate_peak'],
                 commit=r['available'],free=r['free'],disk=r['system_disk'],gpu=r['gpu_free'],page_growth=m['page_growth'],warnings=m['alarms'],
                 aligned=True,load=dict(game=plan['engine'],program=plan['binaries'][kind],scene=case,inputs=expected['frames'],
                      actions=slots[0]['actions'],fixed=slots[0]['steps'],workers=expected['threads'],cold_depth=depth)))
    saved=dict(schema='native-capacity/1',sources=sources,batches=runs,stats=reconstruct(runs))
    save(dest,saved)
    return saved
def verify(path):
    q=json.loads(Path(path).read_bytes())
    ensure(q['schema']=='native-capacity/1'and q['stats']==reconstruct(q['batches']),'cross-check')
    for n,v in sorted(q['stats'].items(),key=lambda kv:int(kv[0])):
        print(n,v['clients'],v['frames'],*[round(v[k],2)for k in ('active_hz','cold_hz','per_active_client','all_active','cpu10k','group_private','commit_min')])
    return q
if __name__=='__main__':verify(sys.argv[1])
