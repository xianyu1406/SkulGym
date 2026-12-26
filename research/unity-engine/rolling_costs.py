"""Separate control occupancy from cold intake waits. Do not subtract overlapping waits."""
from engine_run import *
from collections import Counter,defaultdict
from rolling_lab import LANES,WAVES
from cohort_contract import combine,Segment

def verify_budget(p,x,mode):
    primary=read(p.parent/(p.stem+'-receipts')/(x['tag']+'.intake.json'))
    must(primary['plan']==sha(p),'reference')
    e=envroot('SKUL_EVIDENCE');d=e/'实验'/x['tag']
    q=read(d/'safety.json');history=[json.loads(i)for i in (d/'resources.jsonl').read_bytes().splitlines()]
    must(sha(d/'resources.jsonl')==q['resources']and not q['faults'],'guard record')
    clients=Counter(len(v['processes'])for v in history)
    occupied=Counter()
    max_child=0;peak_system=0
    for r in history:
        loading=sum(1 for z in r['processes'].values()if z['phase']=='boot')
        occupied[loading]+=1;max_child=max(max_child,len(r['processes']))
        peak_system=max(peak_system,sum(z['private']for z in r['processes'].values()))
    must(max_child<=LANES and math.isclose(peak_system,x['resource']['sum_private_peak_observed']),'actual slots')
    segments=[];watch=Counter();reasons=Counter();saved={}
    for v in x['parts']:
        t=Segment(**v['time']);segments.append(t)
        if v['ticket']<=LANES:continue
        f=d/('next-%02d.json'%v['ticket']);s=read(f);saved[f.name]=sha(f)
        must(s['accepted']and s['ticket']==v['ticket']and len(s['windows'])>=2,'intake')
        watch.update(successors=1,windows=len(s['windows']),additional=len(s['windows'])-2,
                     extra_attempts=int(len(s['windows'])>2))
        for r in s['windows']:
            if r['ok']:continue
            category=set()
            if r['spread']>384:category.add('range')
            category.update(v for item in r['rows']for v in item['bounds']['reasons'])
            if any(len(element['peers'])for element in r['rows']):category.add('live_peer')
            if len(set(len(element['peers'])for element in r['rows']))>1:category.add('peer_count_changed')
            reasons.update(category)
    repro=combine(segments,inclusive=q['elapsed'],dispatch=x['wall'],expected_width=LANES)
    must(repro==x['summary']and watch['successors']==LANES*(WAVES-1),'reproduced denominators')
    off,single,both=repro['occupancy']
    return dict(name=x['tag'],method=mode,policy=x['variant'],process_histogram=clients,startup_histogram=occupied,max_live=max_child,
                control_window=single+both,one_active=single,both_active=both,
                either_idle=x['wall']-both,zero_active=off+(x['wall']-repro['active']),seconds=x['wall'],
                starts=watch,holds=reasons,initial_surveys=len(primary['sample']['history'])+1,records=saved)
def inspect(inventory,out):
    e=envroot('SKUL_EVIDENCE');q=e/'核验'/(slug(inventory)+'.json');s=read(q)
    required=s['design']
    records=s['records']
    p=e/'work'/(records[0]['tag'].rsplit('_',1)[0]+'.json')
    must(sha(p)==required,'allocation')
    full=[verify_budget(p,x,s['phase'])for x in records]
    total=defaultdict(Counter);peaks={}
    for v in full:
        a=v['policy'];z=total[a];peaks[a]=max(peaks.get(a,0),v['max_live'])
        z.update({k:v[k]for k in ['seconds','both_active','one_active','zero_active','initial_surveys']})
        z.update(v['starts']);z.update({'cause_'+k:n for k,n in v['holds'].items()})
        z.update(multiple_boot_or_title_samples=sum(n for k,n in v['startup_histogram'].items()if k>1))
    for k,a in total.items():
        must(math.isclose(a['one_active']+a['both_active']+a['zero_active'],a['seconds']),'partition')
        a['capacity_fraction']=(a['one_active']+2*a['both_active'])/(2*a['seconds'])
        print(s['phase'],k,peaks[k],dict(a))
    save(e/'核验'/(slug(out)+'.json'),dict(results=sha(q),groups=full,totals=total,peaks=peaks,code=sha(Path(__file__)),
           boundary='Physical concurrency from all ~0.24 s client samples. Boot phase includes title waits. Exact service occupancy from closed monotonic control intervals, partitioned within whole dispatch time. Simultaneous waiting is never charged twice.'))
if __name__=='__main__':inspect(*sys.argv[1:3])
