"""Use only an already exercised class of fixed, cache-local engine loads."""
import sys
from pathlib import Path
from width_boundary import ORDER,assess,require
from phase_partition import driver,sha,read

def design(m):
    e=m.envroot('SKUL_EVIDENCE')
    candidates=['profile_shadow27_shadow','profile_shadow27_report','grouped_phase27',
        'overlap_seven27_report','overlap_seven27_stage','split8_27_tree_report','split8_27_tree_contrast']
    doc={k:read(e/'核验'/(k+'.json'))for k in candidates}
    must=m.must
    a=doc['split8_27_tree_contrast'];b=doc['overlap_seven27_stage']
    must(a['observed']and a['promotion']and a['result']['case']=='tree'and a['result']['width']==8
          and a['trace']==sha(e/'核验/split8_27_tree_report.json')and b['extend']and b['kind']==7
          and b['source']==sha(e/'核验/overlap_seven27_report.json'),'validated widths')
    origin=m.cell('tree',8,3);signature=m.signature(origin)
    for n,f in ((7,'overlap_seven27_report'),(8,'split8_27_tree_report')):
        q=doc[f];must(q['approved_for_comparison']and len([v for v in q['runs']if v['signature']==signature and v['width']==n])==2,'observed')
    versions={k:sha(Path(__file__).parent/k)for k in ('width_boundary.py','width_issue.py','phase_partition.py','launch_impact.py')}
    must(len(ORDER)==8,'bounded series')
    plan=[dict(origin,slots=w)for w in ORDER]
    return e,plan,dict(runtime=m.guard_code(),code=versions,proposal=sha(next((e/'方法').glob('200-*.md'))),
            prerequisites={k:sha(e/'核验'/(k+'.json'))for k in candidates})
def plan(m,name,until):
    e,cohort,basis=design(m)
    m.register(m.slug(name),cohort,float(until),'Balanced same-time width crossover. Reference control tape only. No player or training.',
                 previous=list(basis['prerequisites']))
    m.save(e/'work'/(name+'.width.json'),dict(source=sha(e/'work'/(name+'.json')),rules=basis))
def verify(m,name):
    e,cohort,basis=design(m)
    file=e/'work'/(m.slug(name)+'.json');pre=read(e/'work'/(name+'.width.json'));s=read(file)
    require(sha(file)==pre['source']and pre['rules']==basis and s['previous']==basis['prerequisites'] and
       [{k:v for k,v in r.items()if k!='label'}for r in s['schedule']]==cohort,'assignment')
    for c in s['schedule']:m.validate_profile(s,c)
    return e,file,s,pre
def report(m,name):
    e,file,s,pre=verify(m,name)
    target=e/'核验'/(name+'_report.json')
    if not target.exists():m.review(name)
    x=read(target)
    require(x['approved_for_comparison']and x['protocol']==sha(file),'eligibility')
    series=[]
    for i,(r,v)in enumerate(zip(s['schedule'],x['runs'],strict=True)):
        g,extra,title=m.validate_profile(s,r);metric=v['measurements']
        receipt=e/'work'/(name+'-receipts')/(r['label']+'.verified.json')
        require(sha(receipt)==v['sha']and read(receipt)['results']==metric and
            metric['finished']and metric['peak']<g.ceiling and not metric['page_growth']and
            not metric['alarms']and all(t['equivalent']for t in v['against_reference'])and
            v['signature']==m.signature(r) and v['width']==r['slots'],'delivery')
        series.append(dict(id=v['sha'],width=r['slots'],frames=metric['inputs'],physics=metric['steps'],callbacks=metric['callbacks'],
            per_actor=r['frames'],active=metric['active'],inclusive=metric['inclusive'],active_hz=metric['rate'],cold_hz=metric['cold'],
            peak=metric['peak'],simultaneous=metric['aggregate_peak'],p99=metric['p99'],cpu_per10k=metric['cpu_per10k'],
            overlap=metric['overlap'],eligible=True))
    answer=dict(summary=assess(series),rows=series,inventory=pre,report=sha(target))
    out=e/'核验'/(name+'_widths.json')
    if out.exists():require(answer==read(out),'recount')
    else:m.save(out,answer)
    print(answer['summary']['change'],answer['summary']['choice'])
if __name__=='__main__':
    m=driver(*sys.argv[1:3]);command=sys.argv[3]
    if command=='plan':plan(m,*sys.argv[4:6])
    elif command=='verify':print('CHECKED',verify(m,sys.argv[4])[3]['source'])
    elif command=='review':report(m,sys.argv[4])
    else:raise ValueError('action')
