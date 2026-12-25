"""Post-hoc comparison with the untouched 24 recording processes.
These are different workloads. Never replace a blocked A/B result with the cross-mode ratio.
"""
from engine_run import *
from evidence import result
from block_review import interval
from collections import Counter
import statistics

def compare(key,published,out):
    e=envroot('SKUL_EVIDENCE');design=e/'work'/(slug(key)+'.json');spec=read(design)
    file=e/'核验'/(slug(published)+'.json');reference=read(file)
    ctrl=read(e/'基准/controller.json');panel=read(e/'基准'/(spec['panel']+'.panel.json'))
    groups={j['case']:j for j in reference['blocks']}
    starts=[];integrity={}
    for b in spec['blocks']:
        name=b['source'];d=e/'实验'/slug(name);p=d/'slot01'
        baseline=read(p/'admission.json');f=result(d);meta=read(d/'manifest.json');o=meta['options']
        must(meta['case']==panel['cases'][b['case']]and f['mode']=='auto'and f['build']=='stock'and f['slots']==1 and
           o['threads']==0 and not o['extra']and o['tape']is None and o['repeats']==1,'old recording')
        must(baseline['dll']==ctrl['files']['bin/SkulGym.dll']and b['sha']==sha(p/'actions.bin')and
           f['frames']==b['frames']and f['frames']==read(p/'latency.json')['frames'],'input evidence')
        g=groups[b['case']];m=f['content'][0];v=read(p/'e000/result.json')
        old=dict(active=f['rate'],cold=f['cold_rate'],init=v['startup'],reset=v['reset'],
              cpu=v['process_cpu']*1.e4/v['frames'],private=f['resource']['peak_private']['1'])
        q=[r for r in reference['rows']if r['case']==b['case']]
        must(len(q)==4 and all(g['budget']==b['frames']and r['frames']<=b['frames']for r in q),'workload')
        for r in q:
            home=e/'实验'/r['tag'];meta=read(home/'manifest.json')
            m2=result(home);r0=m2['content'][0]
            must(meta['options']['tape']['sha']==b['sha']and m2['mode']=='full' and m2['frames']==r['frames'],'replayed reference')
            must(abs(r['measure']['active']-m2['rate'])<1e-8 and abs(r['measure']['cpu']-r0['cpu_10k'])<1e-6,'metric')
        versions={arm:{k:g['means'][arm][k]for k in old}for arm in ('a','b')}
        starts.append(dict(case=b['case'],type=panel['cases'][b['case']]['type'],capture=b['source'],frames=f['frames'],comparable=g['common']==f['frames'],
               capture_terminal=v['terminal'],old=old,**versions))
        integrity[name]=dict(library=baseline['dll'],manifest=sha(d/'manifest.json'),receipt=sha(d/'safety.json'))
    metrics={}
    for part,records in [('all',starts),('untruncated',[v for v in starts if v['comparable']]),('ordinary',[v for v in starts if v['type']=='combat']),('boss',[v for v in starts if v['type']=='boss'])]:
        if not records:continue
        medians={k:{m:statistics.median(r[k][m]for r in records)for m in records[0]['old']}for k in ['old','a','b']}
        ratios={k:{m:interval([v[k][m]/v['old'][m]for v in records])for m in medians['old']}for k in ['a','b']}
        metrics[part]=dict(n=len(records),medians=medians,ratios=ratios)
        print(part,len(records),{k:round(medians[k]['active'],2)for k in medians},'a/old',round(ratios['a']['active']['estimate'],4),
              'b/old',round(ratios['b']['active']['estimate'],4),'cold',round(ratios['b']['cold']['estimate'],4))
    save(e/'核验'/(slug(out)+'.json'),dict(conditions=sha(design),replay=sha(file),agent=ctrl['identity'],
       captured=sum(r['frames']for r in starts),rows=starts,metrics=metrics,integrity=integrity,analysis=sha(Path(__file__)),
       qualification='Historical recording vs two later replays. Autonomous commands and forced actions, instrumentation, time period and sometimes lengths differ. Descriptive only.'))
if __name__=='__main__':compare(*sys.argv[1:4])
