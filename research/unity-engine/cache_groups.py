"""Contrasts at six simultaneous clients. Only game processes change their eligible CPUs."""
from engine_sets import *
from placement_matrix import treatments
from itertools import permutations

def six(tag,until,prior):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    report=e/'核验'/(slug(prior)+'_report.json');v=read(report)
    must(v['approved_for_comparison']and len(v['runs'])==6 and all(r['width']==3 for r in v['runs']),'calibration')
    cp=layout();must(len(cp['cache'])==2 and len(cp['cores'])>=16,'underlying machine')
    t=[cpus(cp,'pair',j)for j in range(1,7)]
    must(sum(len(a)for a in t)==len(set(sum(t,[])))==24 and len(set(cp['allowed'])-set(sum(t,[])))>=8,'leave foreground capacity')
    support={};spec={}
    for case in ('hero','tree'):
        for locality,memory in treatments('locality'):
            origin=condition(case,build='pureclock26',cores=locality,memory=memory)
            cert=envelope(['engine_l3_26',prior],origin)
            must(any(s['slots']==3 for s in cert['samples'])and len(cert['samples'])>=4,'earlier work')
            spec[case,locality]=dict(origin,slots=6)
            support[case,locality]=cert
    rows=[];codes=('os','group','pair')
    orders=[(0,1,2),(2,1,0),(1,2,0),(0,2,1),(2,0,1),(1,0,2)]
    must(set(orders)==set(permutations(range(3))),'balance')
    for j,order in enumerate(orders):
        for key in order:
            rows.append(spec[('hero','tree')[j%2],codes[key]])
    register(tag,rows,until,'Six synchronized processes, one job worker, GC unchanged. Each scene separately balanced by position. Primary: active frames/s, secondary CPU, p99, peak, cold. Candidate for independent verification only if both scene effects are >3%, CPU/geometric throughput-valid work <=105%, p99 <=105%, private peak <=105% and no core divergence or safety issues. Retain every attempt. No claim of a rule for another machine.',
        previous=[prior+'_report','engine_l3_26_report','hero_efficiency26'],envelopes=list(support.values()))
    print('reserved',[(k,v['guard']['instance']) for k,v in support.items()])

def qualify(path):
    from balanced_runs import rebuild
    q=read(path);r=rebuild(q)
    must(q['width']==6 and q['arms']==['os','group','pair']and q['result']==r,'scope')
    checked={}
    for i,option in enumerate(('group','pair')):
        stats={k:{name:v['mean_ratio']for name,v in g[i]['within'].items()}for k,g in r['effects'].items()}
        goals={'rate':min(stats['hz'].values())>1.03,'cpu':max(stats['cpu'].values())<=1.05,
               'tail':max(stats['p99'].values())<=1.05,'memory':max(stats['peak'].values())<=1.05}
        checked[option]=dict(metrics=stats,conditions=goals,verify_further=all(goals.values()))
    return checked
if __name__=='__main__':
    if sys.argv[1]=='plan':six(sys.argv[2],float(sys.argv[3]),sys.argv[4])
    else:print(qualify(Path(sys.argv[1])))
