"""Rebuild all original-engine timing denominators for alternate title load schedules."""
from engine_run import *
from native_capacity_export import reconstruct
from title_costs import read_trial

def extract(names,depth,gap,output):
    e=envroot('SKUL_EVIDENCE');batches=[];identities=[]
    for idx,name in enumerate(names):
        f=e/'核验'/(slug(name)+'_report.json');v=read(f);rows=read_trial(name)
        must(len(rows)==len(v['runs']),'coverage')
        identities.append(sha(f))
        for seq,(z,item)in enumerate(zip(rows,v['runs'])):
            if z['depth']!=depth or z['gap']!=gap:continue
            slotname=item['label'];h=e/'实验'/slotname;m=item['measurements']
            data=read(h/'timing.json');book=e/'work'/(name+'-receipts')/(slotname+'.verified.json')
            proof=read(book);must(sha(book)==item['sha']and proof['results']==m and
                all(a['equivalent']for a in proof['against_reference'])and not m['alarms']and not m['page_growth'],'invalid timings')
            initial=min(q['records'][0]['monotone_begin']for q in data['records'])
            outcomes=[]
            for lane in data['records']:
                k=lane['slot'];folder=h/('slot%02d'%k);t=lane['records'][0]
                rec=m['lanes'][k-1];cbfile=folder/'callbacks-000.tsv'
                must(t==read(folder/'e000/result.json')and rec['zero_ai']and sha(folder/'meter-000.f64')==rec['meter']and
                     sha(cbfile)==rec['callback']and rec['frames']==t['frames'],'client row')
                cols=cbfile.read_text(encoding='utf-8-sig').splitlines()
                calls=int(dict(zip(cols[0].split('\t'),cols[1].split('\t')))['callbacks'])
                outcomes.append(dict(slot=k,entry=t['monotone_begin']-initial,exit=t['monotone_end']-initial,n=t['frames'],
                    actions=rec['masks'],digest=rec['meter'],steps=rec['physics'],callback=calls,cpu=rec['cpu'],no_ai=rec['zero_ai'],terminal=t['terminal']))
            r=m['reserve']
            batches.append(dict(trial=item['sha'],study=idx,order=seq,width=item['width'],lanes=outcomes,active=m['active'],inclusive=m['inclusive'],
                dispatch=proof['launch_s'],ready=z['launch']['span'],overlap=m['overlap'],p95=m['p95'],p99=m['p99'],private=m['peak'],
                sum_private=m['aggregate_peak'],commit=r['available'],free=r['free'],gpu=r['gpu_free'],disk=r['system_disk'],
                page_growth=m['page_growth'],warnings=m['alarms'],aligned=True,load=dict(game=v['engine'],program=v['binaries']['pureclock26'],
                scene=item['profile'],inputs=6000,actions=outcomes[0]['actions'],fixed=6000,workers=1,cold_depth=depth,separation=gap)))
    stats=reconstruct(batches)
    data=dict(schema='native-capacity/1',sources=identities,batches=batches,stats=stats)
    save(e/'核验'/(slug(output)+'.json'),data)
    for k,t in stats.items():print(k,t['batches'],round(t['active_hz'],1),round(t['cold_hz'],1),round(t['cpu10k'],1))
    return data
def contrasts(first,second):
    a=first['batches'];b=second['batches']
    t0={r['trial']for r in a};t1={r['trial']for r in b}
    must(not (t0&t1)and len(t0)==len(a)and len(t1)==len(b),'same exposure')
    z={}
    for k in first['stats']:
        old=first['stats'][k];new=second['stats'][k]
        must(old['frames']==new['frames']and old['clients']==new['clients'],'unequal cohort')
        z[k]={field:new[field]/old[field]-1 for field in ('active_hz','cold_hz','including_wrapper','cpu10k','p99','group_private','first_to_last_ready_s')}
    return z
if __name__=='__main__':
    e=envroot('SKUL_EVIDENCE')
    a=extract(['title_test26'],2,1.25,'native-width-title2_26')
    b=extract(['title_test26'],3,.65,'native-width-title3_26')
    c=extract(['title_gap26','title_larger26','title_test26'],3,.65,'native-width-express26')
    diff=contrasts(a,b);print(diff)
    save(e/'核验/title_release26.json',dict(code=sha(Path(__file__)),paired=diff,series={k:sha(e/'核验'/('native-width-'+k+'.json'))for k in ('title2_26','title3_26','express26')}))
