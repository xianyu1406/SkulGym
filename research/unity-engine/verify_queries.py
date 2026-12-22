"""Audit checked versus unchecked calls. A native check is not an inferred match."""
from time_review import *
from contact_review import proof

def pooled(slot,n):
    total=table(slot/('sentinel-%03d.tsv'%n))
    if not total:return None
    by=Counter()
    with (slot/('index-%03d.tsv'%n)).open(encoding='utf-8-sig')as f:
        for q in csv.DictReader(f,delimiter='\t'):
            if q['reset']=='1':
                by['reset']+=1;continue
            if int(q['oracle'])<0:
                by['unverified']+=1;continue
            by['checked']+=1
            if not (int(q['same'])and q['candidate']==q['oracle']and q['missing']==q['extra']==q['order']=='0'):by['different']+=1
    must((by['checked'],by['unverified'],by['different'])==(total['sampled'],total['used'],total['faults']),'sentinel accounting')
    return dict(total=total,checks=dict(by))

def typed(slot,n):
    total=table(slot/('query-outcome-%03d.tsv'%n))
    if not total:return None
    values={}
    with (slot/('query-usage-%03d.tsv'%n)).open(encoding='utf-8-sig')as f:
        for q in csv.DictReader(f,delimiter='\t'):
            values[q['kind']]={k:int(v)for k,v in q.items()if k!='kind'}
    must(sum(q['used']for q in values.values())==total['used'],'coverage')
    must(sum(q['checked']for q in values.values())==total['sampled'],'callback sampling')
    if total['mode']=='dual':must(not total['used'],'unexpected replacement')
    if not total['faults']:must(all(q['checked']+q['used']==q['attempts'] for q in values.values()),'per-type totals')
    return dict(total=total,by_type=values)
def verify(protocol,dest):
    p=envroot('SKUL_EVIDENCE')
    jobs=read(p/'work'/(slug(protocol)+'.json'))['jobs']
    panels=[];aggregate={};fail=[];types=Counter()
    for job in jobs:
        root=p/'实验'/slug(job[0]);data=read(root/'timing.json');s=read(root/'safety.json')
        must(s['no_clients']and s['save_unchanged']and s['original_binaries_unchanged']and not s['faults'],'unsafe')
        for lane in data['records']:
            home=root/('slot%02d'%lane['slot'])
            for n,ep in enumerate(lane['records']):
                t=Trace(home,n);f=t.facts();opts=t.spec['options']
                if opts['mode']=='auto':
                    origin=home/('sample-%03d'%n)if opts['extra'].get('LAB_WARM')=='1'else home
                    tapetest(t,origin/'actions.bin')
                elif '--tape'in job:
                    item=job[job.index('--tape')+1];must(item.startswith('@runs/'),'tape location')
                    tapetest(t,p/'实验'/item[6:])
                if opts['extra'].get('LAB_CALLBACKS')=='1':
                    m=proof(home,n);must(m['complete']and m['frames']==t.num,'callback')
                record=dict(case=opts['case'],run=job[0],lane=lane['slot'],episode=n,frames=t.num,terminal=t.end['terminal'])
                for kind,fn in [('pool',pooled),('typed',typed)]:
                    info=fn(home,n)
                    if info is None:
                        if opts['extra'].get('LAB_QUERY'if kind=='typed'else'LAB_INDEX')in ('dual','guarded'):raise RuntimeError('probe missing')
                        continue
                    record[kind]=info
                    q=info['total']
                    bucket=aggregate.setdefault(kind,Counter());bucket['episodes']+=1;bucket['frames']+=t.num
                    for k in ('sampled','used','faults','nativeAfter'):bucket[k]+=q[k]
                    if q['faults']:fail.append((job[0],kind,n,q))
                    if kind=='typed':types.update({k:v['checked']for k,v in info['by_type'].items()})
                panels.append(record)
    out=p/'核验'/slug(dest);out.mkdir()
    save(out/'query-checks.json',dict(at=stamp(),guard=aggregate,types_checked=types,failed=fail,status=panels,source=sha(p/'work'/(protocol+'.json'))))
    print('PASS accounting',protocol,'observations',len(panels),'types',len(types),'faults',len(fail),aggregate)
if __name__=='__main__':verify(*sys.argv[1:3])
