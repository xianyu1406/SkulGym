"""Test local reuse of an immutable string membership predicate inside a single valuation.
Same candidate list, original floating arithmetic and order. No model/decision edits.
"""
from engine_run import *
from build_cadence import rewrite
from build_probe import make,replace,before,after
from build_wait_probe import make_poll
from async_wait_plan import arm
import re
def valuation(s):
    declaration='static bool Any(string str,string terms){'
    first=s.index(declaration)
    body=s[first+len(declaration):].split('}',1)[0].strip()
    must(body=="foreach(var term in terms.Split(' '))if(Has(str,term))return true;return false;",'unapproved string method')
    s=replace(s,declaration,'static bool OriginalTermTest(string str,string terms){')
    # Time the existing journal call; serialize the same JSON, to the same channel.
    token='File.AppendAllText(Path.Combine(folder,"decisions.jsonl"),'
    must(s.count(token)==1,'journal call')
    bound=s.index('\n',s.index(token));line=s[s.index(token):bound]
    return replace(s,line,'long fileStart=System.Diagnostics.Stopwatch.GetTimestamp();\n            '+line+'\n            CostOfLogEntry(fileStart);')
def boundary(s):
    s=after(s,'stream++;LoopProbe.Start(root,stream);','Pilot.OpenBudget(root,stream);')
    return after(s,'LoopProbe.End();','Pilot.EndBudget();')
def inject(build,metadata):
    make_poll(build,metadata);p=build/'src'
    s=(p/'Strategy.cs').read_text(encoding='utf-8-sig')
    must('static bool Has(string s,string part){return !String.IsNullOrEmpty(s)&&s.IndexOf(part,StringComparison.OrdinalIgnoreCase)>=0;}'in s,
       'predicate must be pure and ordinal')
    rewrite(p/'Valuation.cs',valuation)
    rewrite(p/'Pool.cs',lambda z:replace(z,'static PoolVerdict AssessPool(string[] gear){','static PoolVerdict PriceOriginal(string[] gear){'))
    rewrite(p/'BenchCore.cs',boundary)
    shutil.copyfile(here/'support/PredicateAudit.cs.in',p/'PredicateAudit.cs')
def build(tag,prior,inventory):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    q=e/'核验'/(slug(inventory)+'.json');ref=d/'builds'/slug(prior)
    base=read(ref/'manifest.json');m=read(ref/'calls.json')
    must(sha(q)==m['source']and m['library']==base['dll']==sha(ref/'bin/SkulGym.dll')and
        read(q)['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'baseline')
    b=make(tag,lambda p:inject(p,read(q)));z=read(b/'manifest.json')
    diff=sorted(k for k,v in z['sources'].items()if base['sources'].get(k)!=v)
    must(diff==['BenchCore.cs','Pool.cs','PredicateAudit.cs','Valuation.cs']and not(set(base['sources'])-set(z['sources'])),'unreviewed change')
    save(b/'reuse.json',dict(base=sha(ref/'manifest.json'),observer=sha(Path(__file__)),comparison=sha(here/'support/PredicateAudit.cs.in'),
        same_controller=z['controller'],changed=diff,source=sha(q),binary=z['dll']))
def treatment(mode):
    must(mode in ('native','audit','paired','memo'),'value path')
    return dict(arm('required'),LAB_PREDICATE=mode)
def plan(key,name,mode,until,prior=None):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');q=d/'builds'/slug(name)/'reuse.json';m=read(q)
    must(time.time()<until<=time.time()+86400 and sha(q.parent/'bin/SkulGym.dll')==m['binary']and m['observer']==sha(Path(__file__)),'program')
    prereq=None
    if mode=='audit':arms=[('audit',67200),('audit',120000)]
    elif mode in ('paired','external'):
        f=e/'核验'/(slug(prior)+'.json');x=read(f)
        must(x['binary']==m['binary']and x['phase']==('audit'if mode=='paired'else'paired')and x['may_proceed']and
            x['analysis']==sha(here/'predicate_review.py'),'preceding checks did not pass')
        prereq=sha(f)
        if mode=='paired':arms=[('paired',120000)]*3
        else:arms=[(g,67200)for g in ('native','memo','memo','native','memo','native','native','memo')]
    else:raise ValueError('phase')
    rows=[];roles={}
    for i,(variant,n)in enumerate(arms):
        label=slug(f'{key}_{i}');roles[label]=variant
        rows.append([label,'--build',name,'--case','castle','--threads','1','--mode','auto','--frames',str(n),'--batch','960',
                '--extra',json.dumps(treatment(variant),separators=(',',':'))])
    spec=dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),capacity=sha(here/'capacity.py'),guard=sha(here/'resources.py'),
       versions={name:m['binary']},jobs=rows,roles=roles,design=sha(e/'基准/design02.json'),probe=sha(q),phase=mode,prior=prereq,
       audit={n:sha(here/n)for n in ('predicate_trial.py','support/PredicateAudit.cs.in','predicate_review.py','async_wait_plan.py',
            'service_review.py','split_review.py','decision_pass.py','session_health.py')},
       purpose='Within one historical appraisal reuse only identical ordinal string pairs. Check every hit against original first. Next run both algorithms twice in alternating order inside a single call, return original, measure full scoring time. Require preserved score bits, explanation, candidate counts and random state. Then time unpaired natural runs separately with either method. Keep all early ends, errors and pressure events. File logging is still unchanged. No training, pruning, item rules or scoring change.')
    save(e/'work'/(slug(key)+'.json'),spec);print('FROZEN',mode,len(arms))
if __name__=='__main__':
    a=sys.argv
    if a[1]=='build':build(*a[2:5])
    else:plan(a[2],a[3],a[4],float(a[5]),a[6]if len(a)>6 else None)
