"""Class-specific, phase-aware forecasting for short, serialized Unity boots.
Never applicable to an open-ended or a different simulation. No change to OS settings.
"""
from engine_sets import *
from evidence import readrows
from collections import Counter

def up64(n):return 64*math.ceil(n/64)
def numbers(peak,at_title,remaining,groups,clients):
    must(all(math.isfinite(x)and x>0 for x in (peak,at_title,remaining))and peak>at_title>=remaining,'ranges')
    must(type(groups)is int and type(clients)is int and groups>=12 and clients>=40,'cold support')
    # Bound both the total and the increment following proof of readiness.
    # 1.5x the largest observed remainder + 64 MiB; round that up separately.
    ready=up64(at_title)
    tail=up64(remaining*1.50+64)
    private=up64(max(peak*1.25,peak+192,ready+tail))
    old=solution(peak)
    # Extra space remains allocated for the single simultaneous boot,
    # plus all of the existing 512 MiB external volatility supplement.
    extra=max(0,old.instance-private)
    guard=dataclasses.replace(old,instance=private,ceiling=private-64)
    must(private>=peak+192 and guard.ceiling>=peak+128 and private<=old.instance and
         guard.ceiling<=old.ceiling and private+extra>=old.instance,'precommitted reserve')
    return dict(peak=peak,ready_high=at_title,ready_ceiling=ready,tail_high=remaining,tail=tail,starts=clients,batches=groups,
       original=dataclasses.asdict(old),guard=dataclasses.asdict(guard),extra=512+extra)
def proof(key,names,profile):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    must(profile['depth']==1 and profile['case']in ('hero','tree')and profile['placement']=='os'and profile['threads']==1,'profile')
    ident=signature(profile);binding={};ids=set();runs=[];records=[]
    for src in names:
        f=e/'核验'/(slug(src)+'_report.json');x=read(f);p=e/'work'/(x['study']+'.json');s=read(p)
        must(x['method']==sha(here/'engine_sets.py')and x['protocol']==sha(p)and
           s['methods']==methods()and s['tapes'][profile['case']]==donor(profile['case'])and
           x['engine']==sha(d/'content/UnityPlayer.dll')and len(x['runs'])==len(s['schedule']),'previous source')
        binding[src]=sha(f)
        for row in x['runs']:
            if row['signature']!=ident:continue
            k=row['label'];n=row['width'];res=row['measurements'];folder=e/'实验'/k
            must(x['cases'][profile['case']]['all_matched']and res['finished']and not res['alarms']and not res['page_growth']and
                 x['binaries'][profile['build']]==sha(d/'builds'/profile['build']/'bin/SkulGym.dll'),'scope')
            h=e/'work'/(src+'-receipts')/(k+'.verified.json')
            must(sha(h)==row['sha']and read(h)['results']==res and k not in ids,'record identity')
            ids.add(k)
            must(sha(folder/'resources.jsonl')==read(folder/'safety.json')['resources']and res['status']==sha(folder/'safety.json'),'monitor log')
            logs=list(readrows(folder/'resources.jsonl'))
            must(all(t['sample_interval']<=1 and not t['pressure']and not t.get('early') for t in logs),'guard history')
            for a in range(1,n+1):
                ready=folder/('slot%02d'%a)/'ready.json';v=read(ready)
                peak=max(t['processes'].get(str(a),{}).get('peak_private',0)for t in logs)
                have=v['at_ready']['private']
                must(v['isolated']and 0<have<=peak and v['at_ready']['peak_private']<=peak and peak<=res['peak'],'process watermarks')
                records.append(dict(batch=k,slot=a,ready=sha(ready),at_title=have,peak=peak,after_ready=peak-have))
            runs.append(dict(label=k,slots=n,receipt=row['sha'],log=sha(folder/'resources.jsonl')))
    counts=Counter(x['slots']for x in runs)
    must(all(counts.get(v,0)>=2 for v in range(1,7)),'missing activity level')
    measures=numbers(max(v['peak']for v in records),max(v['at_title']for v in records),
                 max(v['after_ready']for v in records),len(runs),len(records))
    save(e/'核验'/(slug(key)+'.json'),dict(program=sha(d/'builds'/profile['build']/'bin/SkulGym.dll'),source=sha(Path(__file__)),
       turnover=measures,signature=ident,prior=binding,blocks=runs,samples=records,
       scope='Only this immutable input, scenario, process version, worker, scheduling and GC configuration. One pending initialization at most. Retire earlier. A calibrated envelope is not a prediction of full-game demand.'))
    print('ESTIMATED',measures)
