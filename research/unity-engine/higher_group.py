"""Add measured 7th and 8th clients using the same full reserve as the original six.
Title launches remain serialized and clients wait for a common start.
"""
from engine_sets import *
def larger(spec,n):
    must(type(n)is int and 1<=n<=8 and spec['depth']==1 and spec['placement']=='os'and
         spec['threads']==1 and spec['case']in ('hero','tree')and spec['slots']==1,'fixed workload')
    return dict(spec,slots=n)
def plan(tag,widths,case,parents,until):
    e=envroot('SKUL_EVIDENCE')
    v=condition(case,build='pureclock26')
    sources0=['core_epoch26','pure_steady26','raw_wide26','raw_peak26']
    evidence=envelope(sources0,v)
    known=set()
    previous=['lanes78_26']
    for key in sources0+list(parents):
        record=slug(key)+'_report';previous.append(record);p=e/'核验'/(record+'.json');x=read(p)
        must(x['approved_for_comparison'],'previous eligibility')
        for row in x['groups']:
            if row['signature']==signature(v)and row['comparable']:known.add(row['slots'])
    must(all(all(i in known for i in range(1,n))for n in widths),'all preceding widths measured')
    rows=[larger(v,n)for n in widths]
    register(tag,rows,until,'Higher original-engine throughput under the existing single-start reservation. Keep all eligibility, monitoring and client retirement limits. Only new private replica numbers and group widths differ.',previous=previous,envelopes=[evidence])
