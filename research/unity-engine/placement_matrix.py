"""Counterbalanced, finite tests on measured processors. No host scheduling policy change."""
from engine_sets import *
from itertools import permutations

def treatments(phase):
    if phase=='locality':
        return [('os', 'current'),('group','current'),('pair','current')]
    if phase=='memory':
        return [('os','current'),('os','compact'),('os','sparse')]
    raise ValueError('phase')
def plan_grid(name,phase,width,until):
    must(width in (1,3,4),'needs standard launch reserve')
    conditions=treatments(phase)
    # Each condition occurs twice in each position. Every ordered pair
    # of different conditions has equal adjacency across the full design.
    orders=[(0,1,2),(2,1,0),(1,2,0),(0,2,1),(2,0,1),(1,0,2)]
    must(set(orders)==set(permutations(range(3))),'orders')
    runs=[]
    for i,order in enumerate(orders):
        for cell in order:
            cores,memory=conditions[cell]
            spec=condition('hero'if i%2==0 else 'tree',width=width,build='pureclock26',cores=cores,memory=memory)
            runs.append(spec)
    register(name,runs,until,'Three variants, six triplets, two scripts. Identical original inputs. Include each position once per scenario. Compare ratio within triplets, inspect absolute memory peaks and sensitivity to time; no extrapolation.',previous=['pure_steady26_report','core_epoch26_report','raw_worker26_closed'])
def compare_grid(name,phase,out):
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(name)+'_report.json');q=read(f)
    must(len(q['runs'])==18,'matrix')
    treatments0=treatments(phase);records={}
    for j in range(6):
        vs=q['runs'][3*j:3*j+3];unit={}
        must(len({a['profile']for a in vs})==1 and len({a['width']for a in vs})==1,'uniform')
        for r in vs:
            x=r['signature'];label=treatments0.index((x['placement'],x['setting']));m=r['measurements']
            value=dict(tag=r['label'],case=x['case'],hz=m['rate'],inclusive=m['cold'],cpu=m['cpu_per10k'],peak=m['peak'],group=m['aggregate_peak'],
                p95=m['p95'],p99=m['p99'],mean=m['mean'],agreement=all(t['equivalent']for t in r['against_reference']))
            if x['build']=='pureclock26':
                from real_capacity_review import heap
                heaps=[heap(e/'实验'/r['label']/('slot%02d'%(k+1)))for k in range(r['width'])]
                value.update(mono=max(p['high']['monoHeap']for p in heaps),collections=statistics.fmean(q['changes']for q in heaps))
            unit[label]=value
        must(set(unit)=={0,1,2},'all cells')
        records[j]=unit
    estimates={}
    if q['approved_for_comparison']:
        for label in (1,2):
            estimates[label]={}
            for k in ('hz','inclusive','cpu','peak','group','mono','p95','p99'):
                ratios=[u[label][k]/u[0][k]for u in records.values()]
                estimates[label][k]=dict(blocks=ratios,ratio=statistics.geometric_mean(ratios),
                   range=[min(ratios),max(ratios)],higher=sum(x>1 for x in ratios))
            print(treatments0[label],*[round(estimates[label][k]['ratio'],4)for k in ('hz','inclusive','cpu','peak','mono','p99')])
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(f),code=sha(Path(__file__)),labels=treatments0,raw=records,
          ratios=estimates,scope='Two existing fixed workloads. Six time-ordered triplets share scenarios. Do not treat adjacent controls as independent scenes.'))
if __name__=='__main__':
    if sys.argv[1]=='plan':plan_grid(sys.argv[2],sys.argv[3],int(sys.argv[4]),float(sys.argv[5]))
    else:compare_grid(*sys.argv[1:4])
