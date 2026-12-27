"""Short, observed-only resource validation inside the separately issued laboratory."""
from engine_sets import *
from phase_guard import validate_profile,CERT
import statistics

def guard_code():
    f=here/'group-control.json';t=read(f)
    must(all((here/k).resolve().parent==here and sha(here/k)==v[1]for k,v in t['files'].items())
        and {k for k,v in t['files'].items()if v[0]!=v[1]}=={'engine_bench.py'}and
        {p.name for p in here.glob('*.py')}=={k for k in t['files']if k.endswith('.py')},'separate issued code')
    return sha(f)
def cell(c,n,d):
    must(n in(4,8)and d in (1,3)and c in ('tree','hero'),'scope')
    return dict(condition(c,build='pureclock26',cores='group',depth=d),slots=n,separation=.65 if d==3 else 0.)
def matrix(n):
    cells=[('hero',1),('tree',3),('tree',1),('hero',3)]
    if n==8:cells+=cells[::-1]
    return [cell(k,n,d)for k,d in cells]
def pre(name,until,width,prior=None):
    own=guard_code();e=envroot('SKUL_EVIDENCE');memory=e/'核验'/(CERT+'.json');v=read(memory)
    must(v['valid']and v['driver']==read(here/'group-control.json')['base']and
         v['plan']==sha(next((e/'方法').glob('191-*.md'))),'supported')
    parents=[CERT]+[slug(tag)+'_report'for tag in v['basis']]
    if width==8:
        must(prior,'smaller stage')
        shadow=slug(prior)+'_shadow';a=read(e/'核验'/(shadow+'.json'))
        must(a['qualified']and a['width']==4 and a['memory']==sha(memory)and
            a['controller']==own and a['tag']==prior,'qualification')
        parents.extend((shadow,prior+'_report'))
    else:must(width==4 and not prior,'small verification')
    cases=matrix(width)
    register(name,cases,until,'Observed physical budget under identical engine conditions. Smaller-run shadow first. No player inference or formal outcomes.',
        previous=parents)
def audit_cohort(name):
    e,p,s,_,book=sources(name,0);own=guard_code()
    n=s['schedule'][0]['slots']
    must([{k:v for k,v in r.items()if k!='label'}for r in s['schedule']]==matrix(n),'cohort')
    path=e/'核验'/(slug(name)+'_report.json')
    if not path.exists():report=review(name)
    else:
        report=read(path)
        for i,run in enumerate(report['runs']):
            q=examine(name,i);f=book/(run['label']+'.verified.json')
            must(read(f)==json.loads(json.dumps(q))and sha(f)==run['sha']and run['measurements']==q['results'],'original')
    safe=bool(report['approved_for_comparison']);items=[];grouped=defaultdict(list)
    for t,r in zip(report['runs'],s['schedule'],strict=True):
        g,extra,ceiling=validate_profile(s,r);m=t['measurements']
        low=m['reserve']
        use=bool(m['finished']and len(t['against_reference'])==n and m['peak']<g.ceiling and not m['page_growth']
           and m['callbacks']==m['inputs']==m['steps']==n*r['frames']and not m['alarms']and
           all(x['equivalent']for x in t['against_reference'])and low['available']>=g.commit+2752 and
           low['free']>=g.ram+2752 and low['system_disk']>=g.sys_disk and low['gpu_free']>=g.gpu)
        entry=dict(label=t['label'],check=use,depth=r['depth'],case=r['case'],slots=n,accounted=g.instance,
            reserve=extra,early=g.ceiling,title=ceiling,active=m['rate'],cold=m['cold'],peak=m['peak'],
            p99=m['p99'],group_peak=m['aggregate_peak'],minima=low)
        items.append(entry);safe&=use
        grouped[r['case'],r['depth']].append(entry)
    check=dict(tag=name,width=n,controller=own,software=methods(),review=sha(path),
         memory=sha(e/'核验'/(CERT+'.json')),qualified=safe,rows=items)
    dst=e/'核验'/(name+('_shadow.json'if n==4 else'_comparison.json'))
    if dst.exists():must(read(dst)==check,'repeat audit')
    else:save(dst,check)
    print('QUALIFIED',n,safe,[(c,d,round(statistics.geometric_mean(x['active']for x in items)),
       round(statistics.geometric_mean(x['cold']for x in items)))for (c,d),items in grouped.items()])
if __name__=='__main__':
    if sys.argv[1]=='plan':pre(sys.argv[2],float(sys.argv[3]),int(sys.argv[4]),*sys.argv[5:])
    else:audit_cohort(sys.argv[1])
