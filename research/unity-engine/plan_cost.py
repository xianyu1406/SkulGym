"""Investigate long decision stalls without changing scores, choices or time domains.
Private diagnostic build. Timestamps include pause, allocation and scheduling.
"""
from engine_run import *
from build_probe import make,after,before,replace
from build_cadence import rewrite
from build_wait_probe import make_poll
from async_wait_plan import arm
from service_review import service
from split_review import delivery
from time_review import Trace
from session_health import lane
import numpy as np
from collections import Counter,defaultdict
import re

METHODS=(
 ('Strategy','PlanCore'),('Navigation','Refresh'),('Navigation','Build'),('Navigation','PriceContact'),
 ('Navigation','Go'),('Navigation','Next'),('Navigation','SolveQuery'),('Travel','ApproachDetour'),
 ('Valuation','SnapshotStats'),('Economy','Menu'),('Economy','Collect'),('Market','PriceChoices'),
 ('Shelf','Estimate'),('Valuation','Gain'),('Valuation','Score'),('Services','FieldOffer'),
 ('Battle','Enemy'),('Battle','Fight'),('MythPlanner','Mythology'),('WitchStudy','Study'),
 ('ItemStats','Value'),('BuildValue','Delta'),('Loadout','Score'),('Consequences','Futures'))

def names():
    return [a+'_'+b for a,b in METHODS]
def instrument(s,method,index):
    # Keep the original function body (including each expression and evaluation order).
    # Only wrap simple, non-iterator controller functions. Reject unknown forms.
    pattern=r'(?m)^([ \t]*)((?:(?:public|static|private|internal) )*)([a-zA-Z<>\[\]0-9_.]+) '+re.escape(method)+r'\(([^(){}]*)\)\s*\{'
    matches=list(re.finditer(pattern,s))
    must(len(matches)==1 and matches[0].group(3)not in ('return','new'),'method anchor '+method)
    m=matches[0];indent,flags,kind,args=m.groups()
    parts=[]
    for q in (args.split(',')if args else []):
        field=q.split('=')[0].strip().split()
        must(len(field)==2 or (len(field)==3 and field[0]in ('ref','out')),'unknown signature')
        parts.append((field[0]+' 'if len(field)==3 else'')+field[-1])
    internal='ProfileBody'+str(index)
    head=m.group(0)
    body=head.replace(' '+method+'(',' '+internal+'(')
    probe='''\n@    long started=PlanBudget.Start();
@    try{BODY;}
@    finally{PlanBudget.Finish(ID,started);}
@}
'''.replace('@',indent).replace('BODY',(''if kind=='void'else'return ')+internal+'('+','.join(parts)+')').replace('ID',str(index))
    return s[:m.start()]+head+probe+body+s[m.end():]

def customize(folder,spec):
    make_poll(folder,spec)
    root=folder/'src'
    for j,(fname,method)in enumerate(METHODS):
        rewrite(root/(fname+'.cs'),lambda s:instrument(s,method,j))
    template=here/'support/PlanBudget.cs.in'
    (root/'PlanBudget.cs').write_text(template.read_text('utf8').replace('__COUNT__',str(len(METHODS))),encoding='utf8',newline='\n')
    def border(s):
        token='int key=PlanCore(s);'
        return replace(s,token,'PlanBudget.Open();'+token+'PlanBudget.Close();')
    rewrite(root/'Strategy.cs',border)
    def columns(s):
        keys=' '.join(prefix+a for a in names()for prefix in ('tm_','own_','cnt_'))
        s=replace(s,'skullKey secondKey";','skullKey secondKey '+keys+'";')
        return after(s,'InputCheck.Observed(row);','PlanBudget.Write(row);')
    rewrite(root/'BenchCore.cs',columns)
def compile_probe(tag,prior,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    ref=d/'builds'/slug(prior);q=e/'核验'/(slug(inventory)+'.json');info=read(ref/'calls.json')
    must(sha(q)==info['source']and info['library']==sha(ref/'bin/SkulGym.dll')and
         read(q)['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'base')
    b=make(tag,lambda w:customize(w,read(q)));p=read(b/'manifest.json')
    before=read(ref/'manifest.json')['sources'];fields=p['sources']
    diff=sorted(k for k,v in fields.items()if before.get(k)!=v)
    must(set(diff)=={a+'.cs'for a,_ in METHODS}|{'PlanBudget.cs','BenchCore.cs'}and not(set(before)-set(fields)),'scope')
    save(b/'planner.json',dict(base=info['library'],clock=fields['SimulationClock.cs'],costs=sha(here/'support/PlanBudget.cs.in'),
          names=names(),source=sha(Path(__file__)),modified=diff,binary=p['dll']))
def plan(label,build,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');m=d/'builds'/slug(build)/'planner.json';v=read(m)
    must(time.time()<until<=time.time()+86400 and v['source']==sha(Path(__file__))and v['binary']==sha(m.parent/'bin/SkulGym.dll'),'diagnostic')
    jobs=[];roles={}
    for i,(case,n) in enumerate([('tree',7200),('mirror',72000),('castle',120000),('castle',120000)]):
        tag=slug(f'{label}_{i}')
        jobs.append([tag,'--build',build,'--case',case,'--threads','1','--batch','960','--mode','auto','--frames',str(n),
                  '--extra',json.dumps(arm('required'),separators=(',',':'))]);roles[tag]=case
    spec=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),
         versions={build:v['binary']},jobs=jobs,roles=roles,design=sha(e/'基准/design02.json'),probe=sha(m),
         audit={n:sha(here/n)for n in ('plan_cost.py','support/PlanBudget.cs.in','service_review.py','async_wait_plan.py','split_review.py')},
         purpose='Time nested planning calls after observing occasional second-long decisions. Full action policy unchanged. Count exclusive and inclusive totals, long-call distribution above 100 ms, simultaneous GC counts, network use, and stalls. No claims regarding absolute uninstrumented speed.')
    save(e/'work'/(slug(label)+'.json'),spec);print('FROZEN planner',len(jobs))
def stage_cut(t,indices):
    result={}
    for key in names():
        x=t('own_'+key)[indices];y=t('tm_'+key)[indices];n=t('cnt_'+key)[indices]
        result[key]=dict(inclusive_s=float(y.sum()/1e6),exclusive_s=float(x.sum()/1e6),calls=int(n.sum()),frames=int(np.count_nonzero(n)),
             max_own_ms=float(x.max(initial=0)/1e3),max_ms=float(y.max(initial=0)/1e3))
    return result
def detail(t):
    import gzip
    columns=read(t.recording/'planmeta.json')['columns'].split()
    with gzip.open(t.recording/'ledger.bin.gz','rb')as fd:matrix=np.frombuffer(fd.read(),'<f4').reshape(-1,len(columns))
    must(len(matrix)==t.num and np.array_equal(matrix[:,columns.index('frame')],t('tick')),'ledger alignment')
    network=sum(matrix[:,columns.index(k)]for k in ('nRisk','nForecast','nGuard','nImpact','nTransit'))
    root=t('tm_'+names()[0]);own=sum(t('own_'+key)for key in names())
    must(np.all(np.abs(root-own)<.01)and np.all(t('cnt_'+names()[0])==1)and np.all(t('core')+.01>=root),'disjoint timings')
    high=np.flatnonzero(t('core')>1e5)
    rows=[]
    for i in high:
        costs=sorted([(k,float(t('own_'+k)[i]/1000))for k in names()],key=lambda z:-z[1])
        rows.append(dict(index=int(i),ms=float(t('core')[i]/1000),top=costs[:4],room=int(t('room')[i]),calls=int(network[i]),
           objects=int(t('objects')[i]),action=int(t('held')[i]),gc=int(t('gc0')[i+1]-t('gc0')[i])if i+1<t.num else None))
    return dict(records=rows,high=stage_cut(t,high),all_calls=stage_cut(t,slice(None)),core_s=float(t('core').sum()/1e6),
      outer_s=float((t('core')-root).sum()/1e6),maximum_ms=float(t('core').max()/1e3),total_s=t.end['wall'],
      p99_ms=float(np.quantile(t('core'),.99)/1e3),p999_ms=float(np.quantile(t('core'),.999)/1e3))
def review(label,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(label)+'.json');m=read(p)
    must(all(sha(here/n)==h for n,h in m['audit'].items()),'method')
    groups={}
    for job in m['jobs']:
        d=e/'实验'/slug(job[0]);h=d/'slot01';s,_=service(d);t=Trace(h)
        must(s['programs']==[m['versions'][t.spec['options']['build']]]and s['callback_count']==t.num and
             t.spec['options']['extra']==arm('required')and not t.facts()['checks']['proposed_diff'],'behavior')
        health=lane(h,1,False);delivery0=delivery(t)
        z=detail(t)
        groups[job[0]]=dict(case=t.spec['options']['case'],terminal=t.end['terminal'],n=t.num,source=sha(h/'meter-000.f64'),
           pressure=s['resources']['pressure'],control=delivery0,queries=s['sentinels'],progress=health['metrics'],events=health['types'],**z)
        top=sorted(((k,round(v['exclusive_s'],3))for k,v in z['all_calls'].items()),key=lambda x:-x[1])
        print(job[0],t.num,len(z['records']),round(z['maximum_ms'],1),top[:5])
    save(e/'核验'/(slug(out)+'.json'),dict(protocol=sha(p),groups=groups,code=sha(Path(__file__)),
          scope='Timers can affect scheduling, inlining and collection. Own time includes unwrapped children and observer overhead. Simultaneous collection increments do not identify the allocation owner.'))
if __name__=='__main__':
    a=sys.argv
    if a[1]=='build':compile_probe(*a[2:5])
    elif a[1]=='plan':plan(a[2],a[3],float(a[4]))
    else:review(*a[1:3])
