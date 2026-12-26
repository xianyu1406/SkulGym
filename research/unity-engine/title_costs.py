"""Separate measured launch-stage overlap from synchronized game work.
Launch windows include actor validation, reserve readings and process initialization.
"""
from statistics import fmean
from pathlib import Path
from collections import defaultdict
import math
def require(ok,why):
    if not ok:raise ValueError(why)
def span(entries,limit):
    require(type(limit)is int and 1<=limit<=3 and entries,'group')
    timeline=[];count=0
    for j,e in enumerate(entries):
        a,b=e['enter'],e['done']
        require(e['order']==j+1 and e['earlier']==j and e['completed']and
               math.isfinite(a)and math.isfinite(b)and b>a,'launch order')
        timeline.extend([(a,1),(b,-1)]);count+=b-a
    timeline.sort();busy=0;last=timeline[0][0];s=[0.]*(limit+1)
    for moment,add in timeline:
        s[busy]+=moment-last;last=moment;busy+=add;require(0<=busy<=limit,'simultaneous group')
    total=timeline[-1][0]-timeline[0][0];union=sum(s[1:]);occupied=sum(k*t for k,t in enumerate(s))
    require(busy==0 and math.isclose(sum(s),total)and math.isclose(count,occupied),'interval lengths')
    return dict(span=total,occupancy=s,union=union,peak=max(i for i,v in enumerate(s)if v>0),
           overlap_once=sum(s[2:]),busy_seconds=occupied,concurrent=occupied/total,
           idle=s[0],fraction=sum(s[2:])/total)
def read_trial(name):
    from engine_run import envroot,sha,read,slug
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(name)+'_report.json')
    study=read(p);reg=e/'work'/(name+'.json');s=read(reg)
    require(study['approved_for_comparison']and study['protocol']==sha(reg),'non-matching workload')
    rows=[]
    for r in study['runs']:
        sig=r['signature'];k=r['label'];root=e/'实验'/k;g=root/'launch-window.json';t=read(g);m=r['measurements'];q=span(t['entries'],t['depth'])
        stamp=e/'work'/(name+'-receipts')/(k+'.json')
        require(read(stamp)['receipts']['launch-window.json']==sha(g)and t['depth']==sig['depth']and len(t['entries'])==r['width'],'event records')
        require(math.isclose(q['span'],r['ready']['measured_launch_s'])and t['gap']==sig.get('separation',1.25 if t['depth']>1 else 0.)and
                t['depth']==sig['depth']and q['peak']==r['ready']['depth'],'alignment')
        require(r['width']*sig['frames']==m['inputs']==m['callbacks']and all(v['zero_ai']for v in m['lanes']),'coverage')
        rows.append(dict(launch=q,identity=sha(g),depth=t['depth'],gap=t['gap'],width=r['width'],n=m['inputs'],active=m['active'],inclusive=m['inclusive'],
            process=r['dispatch'],exposure=m['overlap'],active_cpu=sum(x['cpu']for x in m['lanes']),
            cpu=m['cpu_observed'],peak=m['peak'],aggregate=m['aggregate_peak'],available=m['reserve']['available'],p99=m['p99']))
    return rows
def compare(rows):
    by=defaultdict(list)
    for q in rows:
        by[(q['width'],q['depth'],q['gap'])].append(q)
    report=[]
    for k,v in sorted(by.items()):
        total=lambda key:sum(z[key]for z in v)
        high=lambda key:max(z[key]for z in v)
        loading=sum(z['launch']['span']for z in v)
        n=total('n')
        report.append(dict(width=k[0],depth=k[1],gap=k[2],batches=len(v),frames=n,mean_ready=loading/len(v),
           peak_title=max(z['launch']['peak']for z in v),title_fraction=loading/total('inclusive'),
           active_hz=n/total('active'),inclusive_hz=n/total('inclusive'),dispatch_hz=n/total('process'),
           active_cpu_10k=total('active_cpu')*10000/n,full_cpu_10k=total('cpu')*10000/n,
           p99=fmean(q['p99']for q in v),private=high('peak'),private_sum=high('aggregate'),
           min_commit=min(t['available']for t in v),title_overlap=sum(z['launch']['overlap_once']for z in v)/loading))
    return report
def report(output,names):
    from engine_run import envroot,sha,read,slug,save
    e=envroot('SKUL_EVIDENCE')
    rows=[v for k in names for v in read_trial(k)]
    require(len({t['identity']for t in rows})==len(rows),'reuse')
    stats=compare(rows)
    save(e/'核验'/(slug(output)+'.json'),dict(code=sha(Path(__file__)),
       sources={t:sha(e/'核验'/(t+'_report.json'))for t in names},rows=rows,groups=stats,
       scope='Time in launch includes preflight per actor. Count each interval in which two or more initializations overlap only once. Game frames and host admission are separate.'))
    for x in stats:
        print(*[round(x[k],3)for k in ('width','depth','gap','batches','peak_title','mean_ready','active_hz','inclusive_hz','full_cpu_10k','title_overlap')])
if __name__=='__main__':
    import sys
    report(sys.argv[1],sys.argv[2:])
