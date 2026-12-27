"""Only for explicitly measured grouped cold workloads. No generic width waiver."""
from real_capacity import *
from phase_forecast import bound,check_actual

CERT='grouped_phase27'
def validate_profile(s,r):
    e=envroot('SKUL_EVIDENCE')
    proof=e/'核验'/(CERT+'.json')
    must(CERT in s['previous'] and sha(proof)==s['previous'][CERT]and not s['envelopes'],'stage receipt')
    d=read(proof)
    must(d['valid']and d['hardware']==s['topology']and d['schema']=='title-phase-audit/v1'and
        d['source']['phase_forecast.py']==sha(here/'phase_forecast.py') and d['driver']==read(here/'group-control.json')['base'],'issued controller')
    expected={k:v for k,v in r.items()if k not in('label','slots')}
    spec,=[c for c in d['groups']if c['case']==r['case']and c['depth']==r['depth']]
    groups=spec['groups'];measure=bound(groups,r['depth'])
    must(measure==spec['bound']and check_actual(measure,groups)==spec['test']and spec['test']['supported']and
         all(g['workload']==expected for g in groups)and 3<=r['slots']<=8 and
         r['build']=='pureclock26'and r['placement']=='group'and r['threads']==1,'ineligible')
    must(len(s['schedule'])<=8 and r['case']in ('hero','tree')and
         s['binaries']['pureclock26']==d['application']and s['engine']==d['engine']and
         s['tapes'][r['case']]==d['workloads'][r['case']],'scope')
    if r['slots']>7:
        prev=[k for k in s['previous']if k.endswith('_shadow')]
        must(len(prev)==1,'first smaller runs')
        a=read(e/'核验'/(slug(prev[0])+'.json'))
        must(a['qualified']and a['memory']==sha(proof)and a['width']==4 and a['software']==s['methods']and
            a['review']==sha(e/'核验'/(a['tag']+'_report.json')),'shadow')
    g=dataclasses.replace(Guard(),instance=measure['instance'],ceiling=measure['ceiling'])
    must(g.instance>=measure['max_peak']+192 and g.ceiling>=measure['max_peak']+128 and
        g.ceiling<=measure['old']-96 and g.ceiling<g.instance and
        measure['supplement']>=2752+max(256,r['depth']*(measure['old']-g.instance)),'headroom')
    return g,measure['supplement'],measure['ready']

class MeasuredPool(Pool):
    def protect(self):
        super().protect()
        with self.mutex:
            for child,p in self.live.values():
                if child.poll()is not None:continue
                try:peak=p.memory_info().peak_pagefile/M
                except psutil.NoSuchProcess:continue
                if peak>=self.guard.ceiling:
                    self.halt('measured private watermark')
                    raise RuntimeError('retire before private forecast')

class Arrival(Placement):
    def wait(self,timeout):
        entry=self.h.out/('slot%02d'%self.i)/'ready.json'
        check=read(entry)
        with self.h.mutex:
            _,p=self.h.live[self.i]
            must(p.pid==check['pid']and check['isolated']and check['at_ready']['private']<=self.h.title_limit
               and p.memory_info().private<=self.h.title_limit*M,'title exceeded forecast')
        return super().wait(timeout)
