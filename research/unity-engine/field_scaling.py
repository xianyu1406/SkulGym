"""Compute cold, steady and overlapping rates from already verified local sessions.
No different-width totals are multiplied, and no absent suffix is scored as a win.
The small aggregate is usable with Python's standard library away from the game.
"""
import math,json,statistics,sys
from collections import defaultdict,Counter
from pathlib import Path

def ensure(condition,message):
    if not condition:raise ValueError(message)
def summarize(trials):
    strata=defaultdict(list)
    for r in trials:
        fields='case setting placement version budget width'.split()
        key='/'.join(str(r[j])for j in fields)
        ensure(r['width']>=1 and 0<r['inputs']<=r['width']*r['budget']and
          0<=r['usable']<=r['inputs']and r['dispatch']>=r['inclusive']>=r['active']>0 and
          sum(r['ends'].values())==r['width']and 0<=r['overlap']<=1.000001,'exposure')
        ensure(r['peak']<=r['width']*r['single_high']+.2,'concurrent peak')
        ensure(r['commit_low']>=4352 and r['free_low']>=6144 and r['sys_low']>=12288 and
          r['vram_low']>=1536 and r['page_growth']==0 and not r['warnings'],'guard')
        strata[key].append(r)
    agg={}
    for key,rs in sorted(strata.items()):
        def total(k):return sum(r[k]for r in rs)
        def avg(k):return statistics.fmean(r[k]for r in rs)
        def median(k):return statistics.median(r[k]for r in rs)
        def low(k):return min(r[k]for r in rs)
        def high(k):return max(r[k]for r in rs)
        def rate(v,u):return total(v)/total(u)
        z=dict(batches=len(rs),clients=total('width'),width=rs[0]['width'],inputs=total('inputs'),usable=total('usable'),
           active_hz=rate('inputs','active'),inclusive_hz=rate('inputs','inclusive'),dispatch_hz=rate('inputs','dispatch'),
           combat_rate=rate('usable','active'),combat_inclusive=rate('usable','inclusive'),
           active_ends_per_hour=sum(sum(int(v)for k,v in r['ends'].items()if k in ('death','win','victory'))for r in rs)*3600/total('inclusive'),
           cpu_per_10k=10000*rate('cpu','inputs'),cpu_observed=total('cpu_wall'),game_seconds=total('active'),elapsed=total('inclusive'),
           process_elapsed=total('dispatch'),average_us=1.e6*total('active')/total('inputs')*rs[0]['width'],
           low_rate=min(r['inputs']/r['active']for r in rs),high_rate=max(r['inputs']/r['active']for r in rs),
           overlap=sum(r['overlap']*r['active']for r in rs)/total('active'),peak=high('peak'),single_high=high('single_high'),
           commit_low=low('commit_low'),free_low=low('free_low'),vram_low=low('vram_low'),sys_low=low('sys_low'),
           boot_med=median('startup'),reset_med=median('reset'),changed_repeat=total('repeat'),changed_double=total('double'),
           full_overlap_s=sum(r['active']*r['overlap']for r in rs),
           p95_median=median('p95')if all(r['p95'] for r in rs)else None,
           p99_median=median('p99')if all(r['p99'] for r in rs)else None)
        ends=Counter()
        for r in rs:ends.update(r['ends'])
        z['ends']=dict(ends)
        agg[key]=z
    for k,v in agg.items():
        ref=agg.get(k.rsplit('/',1)[0]+'/1')
        if not ref:continue
        for attr in ('active_hz','inclusive_hz','dispatch_hz','combat_inclusive'):
            if ref[attr]:
                v[attr+'_relative']=v[attr]/ref[attr]
                v[attr+'_efficiency']=v[attr+'_relative']/v['width']
    return agg

def extract(studies,destination):
    from real_capacity_review import envroot,here,read,sha,save,slug
    e=envroot('SKUL_EVIDENCE');trials=[];ids=set();identities=[];actors={}
    for name in studies:
        spec=e/'work'/(slug(name)+'.json');ref=e/'核验'/(name+'_report.json')
        s=read(spec);v=read(ref)
        ensure(sha(spec)==v['study']and not v['problems']and len(v['verified'])==len(s['schedule']),'closed study')
        identities.append(dict(plan=sha(spec),check=sha(ref)))
        for r in s['schedule']:
            k=r['label'];n=r['slots'];h=e/'实验'/k
            f=e/'work'/(name+'-receipts')/(k+'.verified.json');o=read(f);a=o['stats'];b=a['stats']
            ensure(k not in ids and sha(f)==v['verified'][k]and o['study']==sha(spec)and not o['issues']and
                 a['inputs']==o['n']and len(o['lanes'])==n and sum(b0['timing']['frames']for b0 in o['lanes'])==o['n'],'identity')
            ids.add(k)
            end=read(h/'safety.json')
            ensure(not end['faults']and end['no_clients']and end['original_binaries_unchanged']and end['save_unchanged']and
              sha(h/'resources.jsonl')==end['resources'],'safety')
            key0=r['build']+'-'+str(r['threads'])
            ensure(actors.setdefault(key0,s['binaries'][r['build']])==s['binaries'][r['build']],'mixed builds')
            counts=Counter();startup=[];reset=[];cpu=0
            for t in o['lanes']:
                l=t['timing'];counts[l['terminal']]+=1;startup.append(l['startup']);reset.append(l['reset']);cpu+=l['process_cpu']
                if r['case']=='tree':ensure(t['fixed']['aligned']and t['checks']['observations']['changed']==0,'fixed state')
            ensure(counts==a['terminals'],'ends')
            def diff(w):return sum(t.get('ancillary',{}).get(w,{}).get('changed',0)for t in o['lanes'])
            z=dict(case=r['case'],setting=r['setting'],placement=r['placement'],version=key0,budget=r['frames'],
              width=n,inputs=o['n'],usable=a['usable'],dispatch=o['elapsed'],inclusive=a['inclusive'],active=a['active'],
              overlap=a.get('overlap',1 if n==1 else None),ends=dict(counts),single_high=o['peak'],peak=a['live_peak'],
              startup=statistics.median(startup),reset=statistics.median(reset),cpu=cpu,cpu_wall=b['CPU_observed'],
              p95=a.get('p95'),p99=a.get('p99'),warnings=b['pressure'],page_growth=b['page_peak']-b['page_start'],
              sys_low=b['minimum']['system_disk'],commit_low=b['minimum']['available'],free_low=b['minimum']['free'],vram_low=b['minimum']['gpu_free'],
              repeat=diff('inputRepeat'),double=diff('inputDouble'),evidence=sha(f))
            trials.append(z)
    dataset=dict(schema=1,studies=identities,engine=actors,cases=trials,rows=summarize(trials),analysis=sha(Path(__file__)),
       definition='Rates are summed inputs divided by summed common wall time. Inclusive includes client startup and exit. Dispatch includes wrapper time but not earlier host surveys or posterior validation. Fixed projections do not cover all state.')
    save(destination,dataset)
    return dataset

def check(path):
    d=json.loads(path.read_bytes());ensure(d['schema']==1 and d['rows']==summarize(d['cases']),'summary')
    ensure(len({v['evidence']for v in d['cases']})==len(d['cases']),'same experiment repeated')
    for key,v in sorted(d['rows'].items()):
        print(key,v['batches'],v['clients'],v['inputs'],*[round(v[a],2)for a in ('active_hz','inclusive_hz','peak','single_high','cpu_per_10k','overlap','commit_low')])
    return d
if __name__=='__main__':
    if sys.argv[1]=='--local':
        from engine_run import envroot,slug
        file=envroot('SKUL_EVIDENCE')/'核验'/(slug(sys.argv[2])+'.json')
        extract(sys.argv[3:],file);check(file)
    else:check(Path(sys.argv[1]))
