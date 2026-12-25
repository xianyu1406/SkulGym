"""Validate immediate-flush journal reuse separately from immutable predicate reuse."""
from engine_run import *
from predicate_trial import inject as valuation,treatment
from build_cadence import rewrite
from build_probe import replace,after,before,make

def redirect(s):
    token='File.AppendAllText(Path.Combine(folder,"decisions.jsonl"),'
    must(s.count(token)==1,'unchanged log declaration')
    raw=s[s.index(token):].splitlines()[0].rstrip()
    must(raw.endswith(');'),'complete append')
    call=raw.replace('File.AppendAllText(','JournalProbe.Write(')[:-2]+',t);'
    return replace(s,raw,call)
def inject(folder,registry):
    valuation(folder,registry)
    f=folder/'src'
    rewrite(f/'Valuation.cs',redirect)
    def hooks(s):
        s=after(s,'Pilot.OpenBudget(root,stream);','JournalProbe.Open(root,stream);')
        return before(s,'Pilot.EndBudget();','JournalProbe.Close();')
    rewrite(f/'BenchCore.cs',hooks)
    shutil.copyfile(here/'support/JournalProbe.cs.in',f/'JournalProbe.cs')
def build(label,prior,inventory):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    q=e/'核验'/(slug(inventory)+'.json');ref=d/'builds'/slug(prior);record=read(ref/'reuse.json')
    must(sha(q)==record['source']and record['binary']==sha(ref/'bin/SkulGym.dll')and record['observer']==sha(here/'predicate_trial.py')and
        read(q)['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'binary identity')
    src=read(ref/'manifest.json')['sources'];b=make(label,lambda f:inject(f,read(q)));manifest=read(b/'manifest.json')
    delta=[k for k,v in manifest['sources'].items()if src.get(k)!=v]
    must(sorted(delta)==['BenchCore.cs','JournalProbe.cs','Valuation.cs']and set(src)<=set(manifest['sources']),'overlay check')
    save(b/'journal.json',dict(generator=sha(Path(__file__)),template=sha(here/'support/JournalProbe.cs.in'),declarations=sha(ref/'reuse.json'),
       prior=record['binary'],reference=record['base'],binary=manifest['dll'],changes=delta))
def options(key):
    values={'check':('native','audit'),'original':('native','original'),'text':('memo','original'),
       'file':('native','stream'),'both':('memo','stream')}
    a,b=values[key]
    return dict(treatment(a),LAB_ENTRYIO=b)
def sequence():
    # Williams design: each cell appears once per period and each other cell
    # precedes it once within a rotation. Each row launches four new clients.
    options0=['original','text','file','both']
    return [[options0[(i+j)%4]for i in (0,1,3,2)]for j in range(4)]
def plan(key,program,phase,until,prior=None,timing=None):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');f=d/'builds'/slug(program)/'journal.json';z=read(f)
    must(z['generator']==sha(Path(__file__))and time.time()<until<=time.time()+86400 and sha(f.parent/'bin/SkulGym.dll')==z['binary'],'registered implementation')
    authorization=None
    if phase=='check':
        runs=[('check',67200),('check',120000)]
    elif phase=='factorial':
        a=e/'核验'/(slug(prior)+'.json');b=e/'核验'/(slug(timing)+'.json')
        x=read(a);v=read(b)
        must(x['binary']==z['binary']and x['phase']=='check'and x['eligible_for_measurement']and x['analysis']==sha(here/'journal_review.py'),'audit of mirror')
        must(v['binary']==z['prior']and v['phase']=='paired'and v['may_proceed']and v['analysis']==sha(here/'predicate_review.py'),'audit of assessment')
        authorization=[sha(a),sha(b)]
        runs=[(g,67200)for row in sequence()for g in row]
    else:raise ValueError(phase)
    jobs=[];roles={}
    for i,(mode,n)in enumerate(runs):
        lab=slug(f'{key}_{i}');roles[lab]=mode
        jobs.append([lab,'--build',program,'--case','castle','--threads','1','--mode','auto','--frames',str(n),'--batch','960',
           '--extra',json.dumps(options(mode),separators=(',',':'))])
    spec=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),
       versions={program:z['binary']},jobs=jobs,roles=roles,design=sha(e/'基准/design02.json'),definition=sha(f),phase=phase,approved_by=authorization,
       audit={n:sha(here/n)for n in ('journal_trial.py','journal_review.py','support/JournalProbe.cs.in','predicate_trial.py','predicate_review.py',
           'support/PredicateAudit.cs.in','service_review.py','split_review.py','async_wait_plan.py','decision_pass.py')},
       purpose='Audit the same transaction log as an untouched original plus a mirror, immediate flush and end-to-end comparison for every line. If both separate audits pass, run a 2x2 activation with the same observer. Four balanced rotations at one ordinary castle profile. Count branch costs separately and first compare active time per actual input, peak decision time and ready-combat rate for both vs original. Include CPU, memory, p99, events, failures and observable progress. Cold restarts only. Not a formal task evaluation.')
    save(e/'work'/(slug(key)+'.json'),spec)
    print('FROZEN',phase,len(jobs))
if __name__=='__main__':
    a=sys.argv
    if a[1]=='build':build(*a[2:5])
    else:plan(a[2],a[3],a[4],float(a[5]),*a[6:8])
