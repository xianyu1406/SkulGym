"""Measure real observations in every transition, including paused input and physics.
Do not remove waits, suppress controls or substitute duration for a measured engine state.
"""
from engine_run import *
from time_review import Trace
from transition_review import intervals
from contact_review import proof
import csv,numpy as np
from collections import Counter,defaultdict

def durations(bounds,n):
    start=0
    for r in bounds:
        i,j,z=int(r['from']),int(r['until']),int(r['flags'])
        must(i==start and i<j<=n and 0<=z<8,'incomplete interval')
        start=j
        yield i,j,z
    must(start==n,'incomplete transition data')

def window(t):
    f=t.slot/('transitions-'+t.folder.name[1:]+'.tsv')
    with f.open(encoding='utf-8-sig')as stream:raw=list(csv.DictReader(stream,delimiter='\t'))
    support=intervals(f,t)
    at=t('endstamp')/t.frequency
    interval=np.diff(np.r_[t('stamp')[0]/t.frequency,at])
    must(np.all(interval>0),'nonmonotone observation')
    rows=[];rom=t('roomNext')!=t('room');phys=t('fixedNext')-t('fixed')
    for (i,j,z),entry in zip(durations(raw,t.num),raw,strict=True):
        r=slice(i,j);cost=float(interval[r].sum())
        delay=int(entry['wait'])/int(entry['frequency'])
        row=dict(flag=z,n=j-i,begin=i,end=j,wall=cost,delay=delay,nominal=qround((j-i)/60),
                 first=i==0,last=j==t.num,scaled=float(t('delta')[r].sum()),physics=int(phys[r].sum()),
                 room_change=int(rom[r].sum()),held_inputs=int(np.count_nonzero(t('held')[r])),
                 pressed=int(np.count_nonzero(t('pressed')[r])),released=int(np.count_nonzero(t('released')[r])),
                 physics_max=int(np.max(phys[r])),enemies=int(np.count_nonzero(t('enemy')[r]>0)))
        must(row['delay']<=row['wall']+.001,'timer window')
        rows.append(row)
    must(abs(sum(z['delay']for z in rows)-support['delay_s'])<1.e-6,'segment delay')
    return rows
def qround(v):return round(float(v),8)
def group(rows):
    note=defaultdict(list);aggregate={}
    for r in rows:note[r['flag']].append(r)
    for k,v in sorted(note.items()):
        sub=[s for s in v if not(s['first']or s['last'])]
        ns=[s['n']for s in sub]
        raw={z:sum(s[z]for s in v)for z in ['n','wall','delay','scaled','physics','room_change','held_inputs','pressed','released','enemies']}
        raw.update(segments=len(v),complete_segments=len(sub),min_n=min(ns)if ns else None,
          median_n=statistics.median(ns)if ns else None,max_n=max(ns)if ns else None,
          frequencies=dict(Counter(ns)),max_step=max(s['physics_max']for s in v))
        aggregate[str(k)]=raw
    return aggregate
def audit(suites,out):
    e=envroot('SKUL_EVIDENCE');versions={};cohorts=defaultdict(list);evidence={};retained=Counter();inputs=Counter()
    for name in suites:
        f=e/'work'/(slug(name)+'.json');p=read(f);versions[name]=sha(f)
        for cmd in p['jobs']:
            label=slug(cmd[0]);root=e/'实验'/label;h=root/'slot01'
            ops=read(root/'manifest.json')['options'];guard=read(root/'safety.json')
            must(guard['save_unchanged']and guard['original_binaries_unchanged']and guard['no_clients']and not guard['faults'],'closure')
            opts=ops['extra'];arm=('pace'if opts.get('LAB_PACE')=='60'else opts.get('LAB_WAIT_FOR','off'))
            key=name+'/'+arm
            must(ops['slots']==1 and ops['mode']in ('auto','full')and opts['LAB_CALLBACKS']=='1','single measured')
            for i in range(ops['repeats']):
                ident=label+'/'+str(i);must(ident not in evidence,'slot duplication')
                t=Trace(h,i);must(proof(h,i)['complete'],'callback')
                inputs[key]+=t.num;retained[key]+=1
                rows=window(t)
                cohorts[key].extend(rows)
                evidence[ident]=dict(tag=label,case=ops['case'],cohort=key,frames=t.num,
                   intervals=rows,source=sha(h/('meter-%03d.f64'%i)),transition_digest=sha(h/('transitions-%03d.tsv'%i)))
    totals={k:group(v)for k,v in cohorts.items()}
    for k,v in totals.items():
        must(sum(r['n']for r in v.values())==inputs[k],'active inputs')
        print(k,retained[k],inputs[k],[(flag,r['complete_segments'],r['median_n'],r['n'],r['physics'],r['pressed'],round(r['delay'],2))for flag,r in v.items()])
    save(e/'核验'/(slug(out)+'.json'),dict(program=sha(Path(__file__)),protocols=versions,observations=evidence,summary=totals,
         limits='Interval flags are observed before each update. First and last intervals retained in totals, excluded from length distribution. Group by repeated process, not by individual ticks. Different campaign seeds do not define a matched contrast.'))
if __name__=='__main__':audit(sys.argv[2:],sys.argv[1])
