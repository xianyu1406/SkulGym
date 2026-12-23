"""Keep the paired input strata separate from autonomous, closed-loop throughput."""
from __future__ import annotations
from engine_run import *
from layers import MODES
from time_review import Trace,paired
from block_review import interval

def measure(a,b):
    names=('active','inclusive','logical','p95','p99','mean','cpu_10k','private','start','reset')
    changes={k:b[k]/a[k]for k in names if a[k]>0 and b[k]>0}
    return changes
def compare(first,second,out):
    root=envroot('SKUL_EVIDENCE');gallery=root/'核验'
    a,b=[read(gallery/slug(t)/'layers.json')for t in (first,second)]
    summary={};evidence=[]
    for name in MODES:
        selected=[s for s in a['rows']if s['role']==name]
        samples=[]
        for x in selected:
            y=next(q for q in b['rows']if q['case']==x['case']and q['role']==x['role'])
            traces=[Trace(root/'实验'/m['tag']/'slot01')for m in (x,y)]
            p,q=traces;must(p.spec['case']==q.spec['case'],'different start')
            paired_state=paired(p,q)
            n=paired_state['common']
            rates=[n*t.frequency/(t('endstamp')[n-1]-t('stamp')[0])for t in traces]
            ratio=measure(x,y)
            if name!='auto':
                must(not paired_state['commands']['mask']['changed']and not paired_state['commands']['held']['changed'],'fixed input changed')
                ratio['prefix']=rates[1]/rates[0]
            sample=dict(a=x['tag'],b=y['tag'],role=name,case=x['case'],common=n,actual=[p.num,q.num],
                ratios=ratio,controller_wall_us=[x['full_controller'],y['full_controller']],
                original_layers_us=[x['observe'],x['plan'],x['record']],candidate_layers_us=[y['observe'],y['plan'],y['record']],
                first_control_mismatch=paired_state['commands']['mask']['first'],
                first_state_mismatch=paired_state['observations']['first'],a_ending=x['terminal'],b_ending=y['terminal'],
                output_a=[x['endpoint'].get(k)for k in ('room','damage','hp','skull')],output_b=[y['endpoint'].get(k)for k in ('room','damage','hp','skull')])
            samples.append(sample)
        common=set.intersection(*(set(v['ratios'])for v in samples))
        results={k:interval([v['ratios'][k]for v in samples])for k in sorted(common)}
        summary[name]=dict(baseline=a['summary'][name],candidate=b['summary'][name],changes=results)
        evidence+=samples
        print(name,'n',len(samples),round(a['summary'][name]['active'],1),round(b['summary'][name]['active'],1),round(results['active']['estimate'],3))
    content=dict(measured=summary,detail=evidence,inputs={k:sha(gallery/k/'layers.json')for k in [first,second]},version=sha(Path(__file__)))
    save(gallery/(slug(out)+'.json'),content)
    print('PASS all measured roles',len(evidence))
if __name__=='__main__':compare(*sys.argv[1:4])
