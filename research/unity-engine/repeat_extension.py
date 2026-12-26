"""Additional diagnostics, not a revision to the registered parallel-state gate."""
from engine_run import *
from time_review import Trace
from repeat_review import predict,epoch
from itertools import combinations
from collections import Counter,defaultdict
import numpy as np
from width_trials import equal
from scaling_witness import describe

def verify(paths):
    counts=Counter();records=[];pairs=[];cohorts=defaultdict(Counter)
    for label,h,expected in paths:
        t=Trace(h)
        must(t.num==6000 and t.spec['options']['mode']=='full'and t.spec['options']['case']=='tree'and
           sha(h/'meter-000.f64')==expected,'frozen short replay')
        origin,unscaled,proof=epoch(t)
        diagnostic,_=predict(t,origin)
        counts.update(diagnostic['counts'])
        counts.update(inputs=t.num,clients=1)
        values={k:t(k).astype('i4')for k in ('inputClear','inputBefore','inputLast','inputRepeat','inputDouble')}
        records.append((dict(file=h.parent.name,slot=h.name,area=label,sha=expected,epoch=proof,origin=origin,
                           flags=diagnostic),values,describe(t)))
    for i,j in combinations(range(len(records)),2):
        x,y=records[i],records[j]
        tag='/'.join(sorted([x[0]['area'],y[0]['area']]))
        v=cohorts[tag];v['pairs']+=1
        flags={k:int(np.count_nonzero(z!=y[1][k]))for k,z in x[1].items()}
        for k,n in flags.items():v[k]+=int(n>0);v[k+'Ticks']+=n
        base=equal(x[2],y[2])
        v['projection']+=int(base['aligned'])
        v['all_fields']+=int(base['aligned']and not any(flags.values()))
        pairs.append(dict(a=i,b=j,area=tag,additional=flags,original=base))
    return dict(coverage=counts,samples=[x[0]for x in records],summary=cohorts,pairs=pairs)
def run(initial,out,comparison=None):
    e=envroot('SKUL_EVIDENCE');q=e/'核验'/(slug(initial)+'.json');v=read(q)
    must(v['phase']=='fixed','original scope')
    items=[];refs=[sha(q)]
    for g in v['reports']:
        for row in g['rows']:
            h=e/'实验'/g['tag']/('slot%02d'%row['slot'])
            items.append(('single'if g['n']==1 else'joint',h,row['meter']))
    if comparison:
        b=e/'核验'/(slug(comparison)+'.json');a=read(b);refs.append(sha(b))
        must(a['phase']=='fixed'and a['program']==v['program'],'same build')
        for g in a['records']:
            for row in g['parts']:
                h=e/'实验'/g['tag']/('slot%02d'%row['ticket'])
                items.append((g['variant'],h,row['meter']))
    result=verify(items)
    save(e/'核验'/(slug(out)+'.json'),dict(sources=refs,code=sha(Path(__file__)),evidence=result,
          scope='Independent extension of earlier fixed-input checks. Pairs share clients. Additional keys and arithmetic timing are distinct from the registered core projection.'))
    print('EXTRA',dict(result['coverage']))
    for k,v in result['summary'].items():print(k,v['pairs'],v['projection'],v['inputRepeat'],v['all_fields'])
if __name__=='__main__':run(*sys.argv[1:4])
