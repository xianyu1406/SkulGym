"""Secondary analysis only. No sorting in the controller or in the strict gate."""
from __future__ import annotations
from engine_run import *
from fidelity import frame_stream,Trace
from collections import Counter
import numpy as np
def multiset(field,values):
    if field=='tiles':return Counter(values)
    must(len(values)%4==0,'segment arity')
    return Counter(tuple(values[i:i+4])for i in range(0,len(values),4))
def summary(key,output):
    base=envroot('SKUL_EVIDENCE');p=base/'核验'/slug(key)/'witness.json'
    source=read(p);by_case={}
    def pick(case,k):
        match=[v for v in source['launches']if v['tag'].endswith(case[-2:]+k)]
        must(len(match)==1,'unique view')
        t=Trace(base/'实验'/match[0]['tag']/'slot01')
        must(sha(t.witness)==match[0]['digest'],'original evidence')
        return t
    for record in source['comparisons']:
        case=record['case'];start,stop=record['arm'].split('_')
        a,b=pick(case,start),pick(case,stop)
        labels=('tiles','segments');same=Counter();different=Counter()
        for left,right in zip(frame_stream(a),frame_stream(b)):
            must(left['frame']==right['frame'],'order')
            for x in labels:
                if left[x]==right[x]:continue
                target=same if multiset(x,left[x])==multiset(x,right[x])else different
                target[x]+=1
        must(all(same[x]+different[x]==record['counts_mapped'].get(x,0)for x in labels),'field accounting')
        n=min(a.num,b.num)
        changes=int(np.sum(a('proposed')[:n]!=b('proposed')[:n]))
        summary0=dict(pair=record['arm'],compared=record['common'],matched=record['mapped_equal'],
             ordering=same,content=different,other_affected=sorted(set(record['counts_mapped'])-set(labels)),
             suggested_change=changes,actual_change=int(np.sum(a('held')[:n]!=b('held')[:n])))
        by_case.setdefault(case,[]).append(summary0)
    for c,group in sorted(by_case.items()):
        print(c,len(group),'same multiset',sum(sum(r['ordering'].values())for r in group),
           'content changes',sum(sum(r['content'].values())for r in group),'other fields',len(set().union(*(r['other_affected']for r in group))),
           'proposals',sum(r['suggested_change']for r in group),'delivery',sum(r['actual_change']for r in group))
    save(base/'核验'/(slug(output)+'.json'),dict(measurements=by_case,script=sha(Path(__file__)),strict=sha(p),
          caution='Diagnostic only. Identical geometry multisets cannot be substituted for ordered trajectory identity.'))
if __name__=='__main__':summary(*sys.argv[1:3])
