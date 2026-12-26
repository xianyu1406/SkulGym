"""Evaluate an immutable, separately acquired block of resource windows once.
No automatic launch, retries, system settings or shutdown operations.
"""
from engine_run import *
from width_trials import admission,needed_disk
def evaluate(rows,drive,count=12):
    must(len(rows)==56 and count==12,'fixed observation period')
    guard=Guard();ends={};all0={}
    for n in range(1,5):
        eligible=[];counts=Counter()
        for row in rows:
            points=row['facts']
            must(len(points)==16,'two complete windows')
            flags=set()
            for a in points:
                record=admission(a,guard,n,1408,needed_disk(120000,960,1,1),drive)
                flags.update(record['causes'])
            if len({x['page_total']for x in points})!=1:flags.add('paging')
            if max(x['available']for x in points)-min(x['available']for x in points)>384:flags.add('commit range')
            eligible.append(not flags);counts.update(flags)
        recent=[x for r in rows[-count:]for x in r['facts']]
        limits=[max(guard.commit,math.ceil(.09*a['limit']))+n*guard.instance+1408 for a in recent]
        d=statistics.median(x['available']-r for x,r in zip(recent,limits))
        ends[n]=dict(qualified=sum(eligible[-count:]),median_margin=d,same_page=len({x['page_total']for x in recent})==1,
                    possible=all(eligible[-count:])and len({x['page_total']for x in recent})==1 and d>=128)
        all0[n]=dict(qualified=sum(eligible),reasons=counts)
    def stats(points):
        data={}
        for k in ('available','free','system_disk','page_total','gpu_free','cpu'):
            values=[x[k]for x in points]
            data[k]=dict(low=min(values),median=statistics.median(values),high=max(values))
        data['duration']=max(x['at']for x in points)-min(x['at']for x in points)
        return data
    return dict(max_possible=max([k for k,v in ends.items()if v['possible']]or [0]),
          overall=all0,tail=ends,summary=stats([x for r in rows for x in r['facts']]),recent=stats(recent))
def audit(tag,review,out):
    e=envroot('SKUL_EVIDENCE');f=e/'work'/(slug(tag)+'.json');p=read(f);g=e/'核验'/(slug(review)+'.json');q=read(g)
    must(q['phase']=='crossover'and sha(f)==q['protocol']and len(q['results'])==len(p['jobs'])==56,'independent data')
    rows=[]
    for cmd in p['jobs']:
        name=slug(cmd[0]);file=e/'work'/(tag+'-admissions')/(name+'.json');scope=read(file);result=q['results'][name]
        must(scope['plan']==sha(f)and result['admission']==sha(file)and not result['flags']['reserve'],'admission')
        r=scope['admission'];v=(r['history']+[r])[-2:]
        must(r['qualified']and r['stable']==2 and not r['page_change']and all(z['ok']for z in v),'last two windows')
        rows.append(dict(name=name,admission=sha(file),facts=[sample['facts']for z in v for sample in z['survey']['readings']]))
    data=evaluate(rows,e.drive[:1])
    save(e/'核验'/(slug(out)+'.json'),dict(method=sha(Path(__file__)),source=sha(g),qualified=q['qualified'],findings=data,
        sequence=[x['admission']for x in rows],ceiling=data['max_possible']if q['qualified']else 0))
    print('PREVIOUS WINDOWS',data['overall'],data['tail'],data['recent'])
if __name__=='__main__':audit(*sys.argv[1:4])
