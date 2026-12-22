"""Report a full census of all original controller FindObjectsOfType calls."""
from time_review import *
from collections import defaultdict

def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f,delimiter='\t'):
            unit=1e6/int(row['frequency'])
            yield dict(kind=row['kind'],caller=row['caller'],tick=int(row['tick']),room=int(row['room']),roots=int(row['roots']),
                 full=unit*int(row['referenceTicks']),alt=unit*int(row['candidateTicks']),difference=int(row['first'])>=0,
                 failure=row['fail'],length=int(row['oracle']),second=int(row['candidate']))
def summarize(values,frames):
    a=np.asarray([v['full']for v in values],dtype='f8')
    b=np.asarray([v['alt']for v in values],dtype='f8')
    failed=Counter(v['failure']for v in values if v['failure'])
    same=sum(v['second']>=0 and not v['difference']and not v['failure']for v in values)
    return dict(queries=len(a),original_us=float(a.sum()/frames),alternative_us=float(b.sum()/frames),
        bad=int(sum(v['difference']for v in values)),identical=same,errors=failed,roots=distribution(np.array([v['roots']for v in values])),
        native=distribution(a),hierarchy=distribution(b),first_bad=[v for v in values if v['difference']or v['failure']][:2])
def report(protocol,folder):
    e=envroot('SKUL_EVIDENCE');dest=e/'核验'/slug(folder);dest.mkdir()
    series=read(e/'work'/(slug(protocol)+'.json'))
    data={}
    for job in series['jobs']:
        d=e/'实验'/slug(job[0])/'slot01'
        t=Trace(d)
        f=launch_record(t)
        audit=list(rows(d/'queries-000.tsv'))
        groups=defaultdict(list)
        for r in audit:
            must(r['tick']<t.num and r['tick']>=0,'outside observation')
            groups[r['caller']+'/'+r['kind']].append(r)
        coverage=summarize(audit,t.num)
        byclass={k:summarize(v,t.num)for k,v in groups.items()}
        data[job[0]]=dict(facts=f,calls=coverage,byclass=byclass,log=sha(d/'queries-000.tsv'))
        largest=sorted(byclass.items(),key=lambda v:-v[1]['original_us'])[:6]
        print(job[0],len(audit),coverage['identical'],coverage['bad'],dict(coverage['errors']),
           [round(coverage[k],1)for k in ('original_us','alternative_us')])
        print([(k.split('/')[-1].split('.')[-1],round(d['original_us'],1),round(d['alternative_us'],1))for k,d in largest])
    save(dest/'summary.json',data);print('PASS queries',len(data))
if __name__=='__main__':report(*sys.argv[1:3])
