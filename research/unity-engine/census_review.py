"""Read active update slots and independent Unity stage times; counts do not establish CPU cost."""
from engine_sets import *
from loop_budget import phases
import csv
def load_profile(s):
    slot=envroot('SKUL_EVIDENCE')/'实验'/s/'slot01';t=Trace(slot)
    def data(p):
        with p.open(encoding='utf-8-sig')as f:return list(csv.DictReader(f,delimiter='\t'))
    cost=slot/'behaviour-cost.tsv';seen=slot/'behaviours.tsv';timefile=slot/'loop-000.tsv'
    q={k:int(v)for k,v in data(cost)[0].items()}
    must(q['frequency']==t.frequency and q['samples']>0 and q['errors']==0,'overhead')
    counts=data(seen)
    active=[]
    for r in counts:
        must(int(r['samples'])==q['samples'],'aligned windows')
        active.append(dict(assembly=r['assembly'],owner=r['type'],kind=r['member'],mean=int(r['observed'])/q['samples'],
          high=int(r['max']),bytes=int(r['ilBytes'])))
    measures=phases(timefile,t.num,t.frequency)
    return dict(census=sha(seen),cost=sha(cost),visits=q['samples'],elapsed=q['ticks']/t.frequency,max_ms=q['maximum']/t.frequency*1000,
       active=sorted(active,key=lambda x:-x['mean']),profile=measures,n=t.num)
def study(key):
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(key)+'_report.json');v=read(f)
    results={r['label']:load_profile(r['label'])for r in v['runs']}
    save(e/'核验'/(key+'_profile.json'),dict(ledger=sha(f),code=sha(Path(__file__)),cases=results))
    for k,q in results.items():print(k,q['visits'],round(q['elapsed'],4),len(q['active']))
if __name__=='__main__':study(sys.argv[1])
