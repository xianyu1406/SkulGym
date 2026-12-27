"""Build an opt-in, passive execution-stage observer on the existing original rendering path."""
from build_random_edges import observe,after,before,build,rewrite
from engine_run import *
from prefix_phases import locked,clock,mismatch,knobs,inspect_one,draws
from engine_only_review import projection
from collections import Counter,defaultdict
from itertools import combinations
import csv

LABEL='Update/ScriptRunDelayedDynamicFrameRate'
def inject(folder):
    observe(folder)
    src=folder/'src'
    rewrite(src/'AgentLink.cs',lambda t:after(t,'GeometryTrial.Install(patches);','ResumeTrace.Install(patches);'))
    def loop(t):
        t=after(t,'RandomEdges.Edge(next);','ResumeTrace.PhaseChanged(next);')
        return before(t,'        internal static void Arm(){','        internal static void StartResume(string dir,int epoch){ResumeTrace.Begin(dir,epoch,names);}\n')
    rewrite(src/'LoopProbe.cs',loop)
    def marks(t):
        t=after(t,'RandomEdges.Open(root,stream);','LoopProbe.StartResume(root,stream);')
        t=before(t,'RandomEdges.Close();','ResumeTrace.Close();')
        t=after(t,'RandomEdges.Begin(tick);','ResumeTrace.Frame(tick);')
        return after(t,'RandomEdges.Finish(t);','ResumeTrace.Finish();')
    rewrite(src/'BenchCore.cs',marks)
    shutil.copyfile(here/'support/ResumeTrace.cs.in',src/'ResumeTrace.cs')
def source():
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    old=e/'核验/repeat_stages27_stages.json';v=read(old)
    check=[q for q in v['pairs']if q['case']=='late']
    must(v['conditions']==locked()and v['checked']and len(check)==15 and all(LABEL in t['phase']['phase_labels']for t in check),'stage evidence')
    return dict(design=sha(next((e.parent/'小骨实战/原版加速与自主玩家26').glob('45-*.md'))),
         parent=sha(old),core=sha(d/'content/Skul_Data/Managed/UnityEngine.CoreModule.dll'),
         programs={k:sha(here/k)for k in ('resume_probe.py','resume_windows.py','support/ResumeTrace.cs.in','build_random_edges.py',
             'random_phase.py','prefix_phases.py','engine_run.py','engine_only_review.py','suite.py')})
def create(app):
    variants=('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','GeometryTrial.cs','LoopProbe.cs','RandomEdges.cs','ResumeTrace.cs')
    folder=build(app,inject,variants,source())
    prior=read(envroot('SKUL_LAB')/'builds/edgephase26/manifest.json')['sources']
    current=read(folder/'manifest.json')['sources']
    must(set(prior)<=set(current)and sorted(k for k,v in current.items()if prior.get(k)!=v)==
        ['AgentLink.cs','BenchCore.cs','LoopProbe.cs','ResumeTrace.cs'],'limited observer')
    print('BUILT',app,sha(folder/'bin/SkulGym.dll'))
def rows_for(tag,app,extended):
    work=['tree','late','late','late','late','tree']if extended else ['late','late']
    flags=knobs(app,dict(LAB_PRESENT_PATH='original',LAB_LOOP='1',LAB_SAMPLE_KIND='edges'))
    flags.update(LAB_EVENTS='1',LAB_RESUME_TRACE='record')
    n=locked()['count']
    return [[slug(f'{tag}_{i:02d}'),'--case',case,'--mode','engine','--build',app,'--threads','1',
        '--frames',str(n),'--batch','960','--extra',json.dumps(flags,separators=(',',':')),
        '--tape','@runs/prefix_source27_inputs/'+case+'.bin']for i,case in enumerate(work)]
def plan(tag,app,until,previous=None):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');origin=source()
    p=d/'builds'/slug(app);cfg=read(p/'engine-only.json')
    must(cfg['extension']==origin and sha(p/'bin/SkulGym.dll')==cfg['program']and time.time()<until<=time.time()+86400,'configuration')
    prior=None
    if previous:
        cert=e/'核验'/(slug(previous)+'_resume.json');item=read(cert)
        must(item['expand']and item['build']==cfg['program'] and item['origin']==origin and
            not item['prior']and len(item['runs'])==2,'evidence')
        prior=dict(tag=previous,receipt=sha(cert))
    rows=rows_for(tag,app,bool(previous))
    save(e/'work'/(slug(tag)+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
        capacity=sha(here/'capacity.py'),design=sha(e/'基准/design02.json'),versions={app:cfg['program']},
        origin=origin,previous=prior,jobs=rows))
    print('REGISTERED',len(rows))
def verify_plan(tag):
    e=envroot('SKUL_EVIDENCE');v=e/'work'/(slug(tag)+'.json');s=read(v);app,=s['versions']
    t=locked()
    must(s['origin']==source()and s['jobs']==rows_for(tag,app,bool(s['previous']))and
       all(sha(e/'实验/prefix_source27_inputs'/(c+'.bin'))==t['reference'][c]['prefix']for c in ('tree','late')),'version')
    if s['previous']:
        b=s['previous'];x=e/'核验'/(slug(b['tag'])+'_resume.json')
        must(sha(x)==b['receipt']and read(x)['expand'],'prerequisite')
    return e,v,s,app
def parse(slot,z,n):
    from resume_windows import counters
    streams={}
    for prefix in ('windows','sources'):
        f=slot/('resume-'+prefix+'.tsv')
        with f.open(encoding='utf-8-sig')as inp:
            streams[prefix]=[{k:(v if k in ('root','leaf')else int(v))for k,v in row.items()}for row in csv.DictReader(inp,delimiter='\t')]
    values=streams['windows'];items=streams['sources']
    observed={tick for tick,rows in z['seen'].items()if any(label==LABEL for label,data in rows)}
    with (slot/'loop-000.tsv').open(encoding='utf-8-sig')as f:labels=[r[0]for r in list(csv.reader(f,delimiter='\t'))[1:]]
    must(LABEL in labels and all(r['stage']==labels.index(LABEL)for r in values),'interval ID')
    answer=counters(values,items,observed,n)
    by=defaultdict(list)
    for r in items:by[r['tick']].append(r)
    return dict(counts=answer,actions=items,marks=values,files={k:sha(slot/('resume-'+k+'.tsv'))for k in streams}),by
def scan(tag):
    from resume_windows import classify
    e,f,s,app=verify_plan(tag);book=e/'work'/(tag+'-receipts');must(read(book/'protocol.json')['protocol']==sha(f),'dispatch')
    runs=[];comp=[];pool=defaultdict(list);build_id=s['versions'][app]
    for row in s['jobs']:
        k=row[0];p=e/'实验'/k;case=row[row.index('--case')+1];h=book/(k+'.json');q=read(h);meta=read(p/'manifest.json')
        tape=e/'实验/prefix_source27_inputs'/(case+'.bin')
        must(not q['exit']and len(q['hashes'])==4 and all(sha(p/name)==digest for name,digest in q['hashes'].items())
            and meta['options']['tape']['sha']==sha(tape)and meta['case']==read(e/'基准/design02.json')['cases'][case]
            and meta['options']['extra']==json.loads(row[row.index('--extra')+1]),'realization')
        w,views=inspect_one(p,tape,build_id,1,int(row[row.index('--frames')+1]));t,=views
        must(w['finished']and not w['alarms']and not w['page_growth']and w['callbacks']==t.num,'delivery')
        phases,z=clock(t.slot,t);observed,bins=parse(t.slot,z,t.num)
        pool[case].append((k,z,bins))
        runs.append(dict(tag=k,case=case,receipt=sha(h),markers=phases,coverage=observed,render=draws(t.slot,'original'),metrics=w))
        print(k,observed['counts'],flush=True)
    for case,group in pool.items():
        for (i,a,x),(j,b,y)in combinations(group,2):
            item=mismatch(a,b);t=item['first_recorded_change']
            cause=classify(item,x.get(t,[]),y.get(t,[]))
            comp.append(dict(case=case,left=i,right=j,phase=item,classification=cause,comparison=projection(a['trace'],b['trace'])))
            print(case,t,str(cause)[:320],flush=True)
    reliable=all(not a['markers']['gaps']and a['coverage']['counts']['valid']and
                 not a['metrics']['lanes'][0]['exceptions']for a in runs)
    expand=bool(reliable and not s['previous'] and all(t['coverage']['counts']['net_inside']>0 for t in runs)
            and all(t['classification']['kind']=='covered change'for t in comp))
    data=dict(protocol=sha(f),origin=s['origin'],prior=s['previous'],build=build_id,runs=runs,pairs=comp,
        reliable=reliable,expand=expand,scope='Task type and observed changes only. Multiple callers in one interval may be indistinguishable.')
    dst=e/'核验'/(tag+'_resume.json')
    if dst.exists():must(read(dst)==json.loads(json.dumps(data)),'repeat')
    else:save(dst,data)
    print('VERIFIED',reliable,'next',expand)
if __name__=='__main__':
    if sys.argv[1]=='build':create(sys.argv[2])
    elif sys.argv[1]=='plan':plan(*sys.argv[2:4],float(sys.argv[4]),*sys.argv[5:])
    else:scan(sys.argv[1])
