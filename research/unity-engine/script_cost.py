"""Selectively profile script callbacks. Calls include nested work and entry instrumentation."""
from engine_sets import *
from loop_budget import phases
import csv
def detail(spot):
    d=envroot('SKUL_LAB');h=Path(spot)
    data=read(d/'builds/scripts26/counters.json');names=data['targets']
    must(data['program']==read(h/'admission.json')['dll'],'instrumented program')
    f=h/'script-us.tsv';t=Trace(h)
    with f.open(encoding='utf-8-sig')as stream:
        rows=[{k:int(v)for k,v in row.items()}for row in csv.DictReader(stream,delimiter='\t')]
    must(sorted(row['id']for row in rows)==list(range(len(names))),'unobserved counters')
    totals=[]
    for r in rows:
        a,b,c=names[r['id']];must(t.frequency==r['frequency']and r['n']>=0 and 0<=r['max']<=r['sum'],'time bounds')
        totals.append(dict(source=a,owner=b,method=c,invocations=r['n'],per_frame_us=r['sum']*1e6/t.frequency/t.num,
              peak_us=r['max']*1e6/t.frequency))
    return dict(raw=sha(f),index=sha(d/'builds/scripts26/counters.json'),control=t.num,
        schedule=phases(h/'loop-000.tsv',t.num,t.frequency),costs=sorted(totals,key=lambda v:-v['per_frame_us']))
def inspect(key):
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(key)+'_report.json');v=read(f)
    observations={}
    for r in v['runs']:
        k=r['label'];p=e/'实验'/k/'slot01'
        if r['signature']['flags'].get('LAB_OBSERVE_CPU')!='measure':continue
        q=detail(p)
        must(q['control']==r['measurements']['inputs'],'reach')
        observations[k]=q
        print(r['profile'],len(q['costs']),[(z['owner'],round(z['per_frame_us'],2))for z in q['costs'][:7]])
    save(e/'核验'/(key+'_costs.json'),dict(code=sha(Path(__file__)),measure=sha(f),profiles=observations,
       scope='Synchronous callback intervals include nested callbacks. These are cost hypotheses. Do not infer that a callback may be dropped or that a cost reduction transfers to end-to-end rates.'))
if __name__=='__main__':inspect(sys.argv[1])
