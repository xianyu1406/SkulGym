"""Recompute throughput and pricing of two placements on the same hardware and input."""
from engine_sets import *
from native_capacity_export import reconstruct
import statistics,csv

def product(names,case,placement,depth=1,with_gap=False):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    want=signature(condition(case,build='pureclock26',cores=placement))
    want['depth']=depth
    if with_gap:want['separation']=.65 if depth==3 else 0.
    results=[];provenance=[]
    for j,name in enumerate(names):
        p=e/'work'/(slug(name)+'.json');f=e/'核验'/(name+'_report.json');plan=read(p);study=read(f)
        must(study['protocol']==sha(p)and study['approved_for_comparison']and
             plan['engine']==sha(d/'content/UnityPlayer.dll')and
             plan['binaries']['pureclock26']==sha(d/'builds/pureclock26/bin/SkulGym.dll')and
             plan['topology']==layout()and plan['tapes'][case]==donor(case),'protocol')
        provenance.append(sha(f))
        for i,row in enumerate(study['runs']):
            if row['signature']!=want:continue
            k=row['label'];h=e/'实验'/k;safety=read(h/'safety.json')
            meta=read(h/'manifest.json');rec=p.parent/(name+'-receipts')/(k+'.verified.json')
            q=read(rec);v=q['results'];width=row['width'];stat=read(h/'timing.json')['records']
            must(sha(rec)==row['sha']and v==row['measurements']and v['finished']and meta['placement']==placement
                 and meta['protocol']==sha(p)and safety['no_clients']and safety['original_binaries_unchanged']and
                 safety['save_unchanged']and not safety['faults']and sha(h/'resources.jsonl')==safety['resources'],'evidence')
            checks=q.get('against_reference',q.get('checks',[]))
            must(len(checks)==width==len(stat) and all(b['equivalent']for b in checks),'state')
            origin=min(a['records'][0]['monotone_begin']for a in stat)
            lanes=[]
            for recording in stat:
                n=recording['slot'];template=h/('slot%02d'%n)
                action=recording['records'][0];m=v['lanes'][n-1];where=read(template/'placement.json')
                must(where['mode']==placement and sorted(where['actual'])==cpus(plan['topology'],placement,n)
                     and sha(template/'meter-000.f64')==m['meter']and sha(template/'callbacks-000.tsv')==m['callback']and
                     not any(m['detail_us'][s]for s in ('observe','decide','record'))and
                     action==read(template/'e000/result.json')and action['frames']==m['frames'],'client proof')
                with (template/'callbacks-000.tsv').open(encoding='utf-8-sig')as ar:
                    flags=list(csv.DictReader(ar,delimiter='\t'))
                must(len(flags)==1 and not any(int(flags[0][n0]) for n0 in ('missingOrMultiple','late','extra')),'callbacks')
                lanes.append(dict(slot=n,entry=action['monotone_begin']-origin,exit=action['monotone_end']-origin,n=m['frames'],
                    cpu=m['cpu'],digest=m['meter'],actions=m['masks'],steps=m['physics'],callback=int(flags[0]['callbacks']),
                    no_ai=m['zero_ai'],terminal=m['terminal']))
            r=v['reserve'];gate=q.get('setup',q.get('launch'))
            results.append(dict(trial=row['sha'],study=j,order=i,width=width,lanes=lanes,active=v['active'],inclusive=v['inclusive'],
                dispatch=q.get('launch_s',q.get('elapsed')),ready=gate['measured_launch_s'],overlap=v['overlap'],
                p95=v['p95'],p99=v['p99'],private=v['peak'],sum_private=v['aggregate_peak'],commit=r['available'],free=r['free'],
                disk=r['system_disk'],gpu=r['gpu_free'],page_growth=v['page_growth'],warnings=v['alarms'],aligned=True,
                load=dict(game=plan['engine'],program=plan['binaries']['pureclock26'],scene=case,inputs=want['frames'],
                     actions=lanes[0]['actions'],fixed=lanes[0]['steps'],workers=1,cold_depth=depth,placement=placement)))
    return dict(schema='native-capacity/1',sources=provenance,batches=results,stats=reconstruct(results))

def paired(names,case,tag):
    a=product(names,case,'os');b=product(names,case,'group')
    must(a['sources']==b['sources']and set(a['stats'])==set(b['stats']),'matched widths')
    e=envroot('SKUL_EVIDENCE');outcomes={}
    for key in names:
        v=read(e/'核验'/(key+'_check.json'));w=str(v['width'])
        must(v['review']==sha(e/'核验'/(key+'_report.json'))and v['results'][case]['eligible'],'precommitted comparison')
        outcomes[w]=v['results'][case]['measures']
    save(e/'核验'/(slug(tag)+'.json'),dict(baseline=a,local=b,paired=outcomes,case=case,method=sha(Path(__file__))))
if __name__=='__main__':paired(sys.argv[3:],sys.argv[1],sys.argv[2])
