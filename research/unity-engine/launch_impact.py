"""Recover additive start/reset/close time and rates from measured batch intervals.

Standard library only. A smaller fixed cost may help short jobs while leaving
active work unchanged. A projected crossover is not a throughput guarantee.
"""
from collections import defaultdict
from pathlib import Path
import hashlib,json,math,statistics,sys
def must(q,why):
    if not q:raise ValueError(why)
def read(path):return json.loads(path.read_bytes())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()
def geo(q):
    data=list(q)
    must(data and all(math.isfinite(z)and z>0 for z in data),'strictly positive')
    return statistics.geometric_mean(data)
def paired(rows):
    """Rows for one workload and concurrency. Keep opposite orders separate."""
    must([r['depth']for r in rows]in ([1,3,3,1],[3,1,1,3]),'counterbalance')
    must(len({(r['case'],r['width'],r['steps'])for r in rows})==1,'matched load')
    for r in rows:
        must(0<r['active']<=r['inclusive'] and 0<r['steps'] and r['width']>0 and
             math.isclose(r['rate'],r['steps']/r['active'],rel_tol=1e-10)and
             math.isclose(r['cold'],r['steps']/r['inclusive'],rel_tol=1e-10),'rates')
    base,fast=([r for r in rows if r['depth']==n]for n in (1,3))
    ratios={k:[b[k]/a[k] for a,b in zip(base,fast)]for k in ('rate','cold','cpu_per10k','p99','peak','aggregate_peak')}
    aggregate={k:geo(v)for k,v in ratios.items()}
    def mean(group,k):return statistics.mean(r[k]for r in group)
    def stages(group):
        return dict(active_s=mean(group,'active'),other_s=mean(group,'inclusive')-mean(group,'active'),
           inclusive_s=mean(group,'inclusive'),active_rate=geo(r['rate']for r in group),inclusive_rate=geo(r['cold']for r in group))
    a=stages(base);b=stages(fast)
    earlier=a['other_s']-b['other_s'];faster=a['active_s']-b['active_s']
    delta=a['inclusive_s']-b['inclusive_s']
    must(math.isclose(earlier+faster,delta,abs_tol=1e-10),'time budget')
    # Linear cost projection with one unchanged startup. The scenario remains
    # entirely hypothetical when load growth changes engine activity or memory.
    crossing=-earlier/faster if faster and earlier*faster<0 else None
    return dict(width=rows[0]['width'],case=rows[0]['case'],steps=rows[0]['steps'],
        serialized=a,overlapped=b,ratios=aggregate,pairs=ratios,reduced_seconds=dict(active=faster,outside=earlier,all=delta),
        projected_crossover_units=crossing)
def reduce_trial(study,decision):
    must(study['approved_for_comparison']and all(w['all_matched']and w['complete']for w in study['cases'].values()),'incomplete')
    classes=defaultdict(list);specs={};keys=set();costs=[]
    for r in study['runs']:
        sig=r['signature'];m=r['measurements'];c=sig['case'];n=r['width'];z=sig['depth']
        must(sigsafe(sig,z)and c==r['profile']and r['label']not in keys and m['label']==r['label']and m['slots']==n,'spec')
        keys.add(r['label'])
        same={k:v for k,v in sig.items()if k not in ('depth','separation')}
        must(specs.setdefault(c,same)==same,'multiple changes')
        must(m['finished']and not m['page_growth'] and not m['alarms'] and
             m['callbacks']==m['steps']==m['inputs']==n*sig['frames']and len(r['against_reference'])==len(m['lanes'])==n and
             all(lane['zero_ai']and lane['workers']==1 and lane['frames']==sig['frames']for lane in m['lanes'])and
             all(w['equivalent']and not w['command_changes']and not w['projected_changes'] and
                 w['common']==sig['frames']for w in r['against_reference']),'work')
        costs.append(m)
        classes[c,n].append(dict(case=c,width=n,depth=z,**{k:m[k]for k in ('steps','active','inclusive','rate','cold','cpu_per10k','p99','peak','aggregate_peak')}))
    actual={};arms={(z['case'],z['width']):z for z in decision['analyses']}
    must(set(arms)==set(classes),'coverage')
    for key,records in classes.items():
        v=paired(records)
        must(arms[key]['eligible']and all(math.isclose(y,arms[key]['ratios'][k]['ratio'],rel_tol=1e-10)for k,y in v['ratios'].items()),'ratio check')
        actual[key]=v
    extend=True
    for c in study['cases']:
        ratios={k:geo(v['ratios'][k]for (name,_),v in actual.items()if name==c)for k in ('rate','cold')}
        good=ratios['rate']>=.88 and ratios['cold']>=1.05
        must(decision['results'][c]['eligible']==good,'threshold')
        extend&=good
    must(extend==decision['extend'],'continuation')
    return dict(cells=[actual[k]for k in sorted(actual)],support=extend,
       verification={k:v['differences_among_matching']for k,v in study['cases'].items()},
       totals=dict(batches=len(keys),clients=sum(m['slots']for m in costs),frames=sum(m['steps']for m in costs),
           cpu_s=sum(m['cpu_observed']for m in costs),active_s=sum(m['active']for m in costs),inclusive_s=sum(m['inclusive']for m in costs),
           max_private_mib=max(m['peak']for m in costs),max_aggregate_mib=max(m['aggregate_peak']for m in costs),
           minima={k:min(m['reserve'][k]for m in costs)for k in ('available','free','gpu_free','system_disk')}))
def sigsafe(s,z):
    return z in (1,3)and (s['separation']==0 if z==1 else s['separation']>0)and s['placement']=='group'and s['threads']==1
def audit(raw,proof):
    v=read(proof);must(sha(raw)==v['source'],'link')
    return dict(raw=sha(raw),admission=sha(proof),code=sha(Path(__file__)),**reduce_trial(read(raw),v))
if __name__=='__main__':
    for q in sys.argv[1:]:
        f=Path(q);must(f.name.endswith('_stage.json'),'path')
        v=audit(f.with_name(f.name[:-11]+'_report.json'),f)
        print(json.dumps(v,ensure_ascii=False,allow_nan=False))
