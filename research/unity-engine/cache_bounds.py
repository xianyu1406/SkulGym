"""Use the earlier two-phase memory calculation only for verified cache-local workloads."""
from engine_sets import *
from wide_budget import numbers,up64
from collections import Counter

def observe(starting):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    scope=condition(starting,build='pureclock26',cores='group')
    names=['engine_l3_26','group_flight26','group_range26','cache_six26','cache6_confirm26','cache7_confirm26','cache8_confirm26']
    scans=[];blocks=[];previous={};seen=set();widths=Counter()
    for key in names:
        file=e/'核验'/(key+'_report.json');r=read(file);plan=e/'work'/(key+'.json');s=read(plan)
        must(r['approved_for_comparison']and r['method']==sha(here/'engine_sets.py')and r['protocol']==sha(plan)and
           s['engine']==sha(d/'content/UnityPlayer.dll')and s['binaries']['pureclock26']==sha(d/'builds/pureclock26/bin/SkulGym.dll')and
           s['methods']==methods()and s['topology']==layout()and s['tapes'][starting]==donor(starting),'prior source')
        previous[key]=sha(file)
        for row in r['runs']:
            if row['signature']!=signature(scope):continue
            k=row['label'];n=row['width'];v=row['measurements']
            receipt=e/'work'/(key+'-receipts')/(k+'.verified.json');h=e/'实验'/k
            must(k not in seen and sha(receipt)==row['sha']and read(receipt)['results']==v and v['finished']and
                v['callbacks']==v['inputs']==v['steps']==scope['frames']*n and not v['alarms']and not v['page_growth'],'closed sample')
            seen.add(k);widths[n]+=1
            f=h/'resources.jsonl';logs=list(readrows(f));safe=read(h/'safety.json')
            must(safe['resources']==sha(f)and not safe['faults']and safe['no_clients']and safe['save_unchanged']and
                 safe['original_binaries_unchanged']and all(t['sample_interval']<=1 and not t['pressure']and not t.get('early')for t in logs),'coverage')
            blocks.append(dict(label=k,slots=n,receipt=sha(receipt),log=sha(f)))
            for j in range(1,n+1):
                slot=h/('slot%02d'%j);entry=slot/'ready.json';x=read(entry)
                place=read(slot/'placement.json')
                must(sorted(place['actual'])==cpus(s['topology'],'group',j)and place['mode']=='group','cache identity')
                high=max(t['processes'].get(str(j),{}).get('peak_private',0)for t in logs)
                title=x['at_ready']['private']
                must(x['isolated']and 0<title<=high<=v['peak']and x['at_ready']['peak_private']<=high,'phase peak')
                scans.append(dict(batch=k,slot=j,ready=sha(entry),at_title=title,peak=high,after_ready=high-title))
    must(all(widths[n]>=2 for n in range(1,9))and len(seen)>=16 and len(scans)>=72,'need full measured support before extrapolation')
    measures=numbers(max(v['peak']for v in scans),max(v['at_title']for v in scans),max(v['after_ready']for v in scans),len(blocks),len(scans))
    return dict(signature=signature(scope),turnover=measures,source=sha(here/'wide_budget.py'),computation=sha(Path(__file__)),
        program=sha(d/'builds/pureclock26/bin/SkulGym.dll'),prior=previous,blocks=blocks,samples=scans,counts=dict(widths),
        engine=sha(d/'content/UnityPlayer.dll'),guard=sha(here/'resources.py'),floor=2752,
        scope='Same execution footprint only. Serial starts with independently observed readiness. Private-memory early exit unchanged or earlier. Keep a separate 2752 MiB margin before admission. No headroom claims for policy, displays or other game scenes.')
def save_profile(case,name):
    x=observe(case);e=envroot('SKUL_EVIDENCE')
    save(e/'核验'/(slug(name)+'.json'),x)
    print(case,len(x['blocks']),len(x['samples']),x['counts'],x['turnover'])
if __name__=='__main__':save_profile(*sys.argv[1:3])
