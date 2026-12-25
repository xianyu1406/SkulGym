"""Count new work relative to a signed historical snapshot, without double counting.
Admission capacity describes specific startup snapshots, not a sustainable dispatch rate.
"""
from engine_run import *
from collections import Counter
import csv

def load(e,label):
    h=e/'成本'/slug(label);m=read(h/'summary.json')
    p=h/'attempts.csv';must(sha(p)==m['table']and not m['active_at_open'],'open or changed cut')
    with p.open(encoding='utf-8-sig')as stream:source=list(csv.DictReader(stream))
    rows={s['tag']:s for s in source}
    must(len(rows)==len(source)==m['closed'],'complete unique labels')
    return rows,m
def incremental(x,y):
    must(set(x)<=set(y),'historical attempt missing')
    for k,row in x.items():
        for field in ('safety','resource_digest','admissions','frames','status','closed'):
            must(row[field]==y[k][field],'sealed field changed '+k+' / '+field)
    return [q for k,q in y.items()if k not in x]
def inspect(e,items):
    groups=Counter();starts=Counter();modes=Counter();change=Counter();slots=Counter()
    pressure=[];unsafe=[];notices=[];missing=[];nominal=[];preflight=[]
    for row in items:
        key=slug(row['tag']);d=e/'实验'/key
        must(sha(d/'safety.json')==row['safety'],'safety digest')
        r=read(d/'safety.json')
        must(r['admissions']==int(row['admissions'])and r['resources']==row['resource_digest'],'original admission')
        if not (r['no_clients']and r['original_binaries_unchanged']and r['save_unchanged']):unsafe.append(key)
        if r['faults']:notices.append(key)
        for k in ('frames','admissions','closed','memory_samples','alerts'):change[k]+=int(row[k]or 0)
        for k in ('elapsed','cpu_low','active_seconds'):change[k]+=float(row[k]or 0)
        if row['pressure']:pressure.append(key)
        modes[row['status']]+=1;slots[int(row['admissions'])]+=1
        p=d/'preflight.json'
        if not p.exists():missing.append(key);continue
        s=read(p)
        if not all(k in s for k in ('guard','facts','cohort'))or not s.get('cohort'):
            missing.append(key);continue
        details=s['facts'];guard=s['guard'];cap=s['cohort']
        starts[cap['max_safe']]+=1
        guard_id=tuple(guard[k]for k in ('instance','ram','commit','sys_disk','gpu'))
        groups[str(guard_id)]+=1
        info=dict(tag=key,version=sha(p),maximum=cap['max_safe'],request=s['slots_requested'],admissions=r['admissions'],rules=list(guard_id),
             snapshot={k:details[k]for k in ['free','available','gpu_free','system_disk','page_total','cpu']},reasons=cap['by_slots'])
        preflight.append(info)
        if guard_id[:4]==(2048,6144,4352,12288):nominal.append(info)
    limits={}
    if nominal:
        for width in [1,2,3,4,5]:
            reasons=Counter();samples=0
            for s in nominal:
                if str(width)not in s['reasons']:continue
                samples+=1;why=s['reasons'][str(width)]
                if not why:reasons['eligible']+=1
                else:reasons.update(why)
            limits[width]=dict(total=samples,reasons=reasons)
    available={}
    for key in ('available','free','system_disk','gpu_free','page_total'):
        a=[s['snapshot'][key]for s in nominal]
        if a:available[key]=dict(minimum=min(a),maximum=max(a),median=statistics.median(a))
    def metrics(label):
        a=[float(r[label])for r in items if r[label]]
        return dict(n=len(a),min=min(a),max=max(a))if a else None
    actual={k:metrics(k)for k in ['peak_private','concurrent_obs','physical_free','virtual_available','system_disk','gpu_free','page_increase','host_load']}
    return dict(measured=actual,totals=change,status=modes,admitted_width=slots,preflight_ceiling=starts,counts_by_guard=groups,
          standard_limits=limits,standard_start=available,nonstandard=len(preflight)-len(nominal),missing=missing,quarantines=pressure,
          protection_failures=unsafe,supervisor_flags=notices,preflights=preflight,attempts=len(items),first=min(r['started']for r in items),last=max(r['finished']for r in items))
def compare(prior,new,out):
    e=envroot('SKUL_EVIDENCE');x,b=load(e,prior);y,z=load(e,new)
    rows=incremental(x,y);must(rows,'no incremental work')
    q=inspect(e,rows)
    save(e/'核验'/(slug(out)+'.json'),dict(earlier=b['table'],current=z['table'],script=sha(Path(__file__)),**q,
       scope='New registered attempts since the named earlier cost cut. Includes refusals, engineering controls and interruptions. Each preflight samples one moment. Availability is not a sustained concurrency guarantee. A pressure flag is not the same thing as a broken save or crash.'))
    print('DELTA',q['attempts'],dict(q['totals']),dict(q['status']),dict(q['admitted_width']))
    print(q['standard_limits'],q['measured'],q['protection_failures'])
if __name__=='__main__':compare(*sys.argv[1:4])
