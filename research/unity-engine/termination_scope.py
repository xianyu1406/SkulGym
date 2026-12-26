"""Record two boundaries without changing active controls, native callbacks or cleanup."""
from engine_run import *
from build_probe import make,before,replace
from build_cadence import rewrite
from journal_trial import inject
from termination_review import BEGIN,END,observe,counts
from width_trials import job,schedule,params
import copy

def markers(text):
    mark0='UnityEngine.Debug.Log('+json.dumps(BEGIN)+');'
    mark1='UnityEngine.Debug.Log('+json.dumps(END)+');'
    text=before(text,'                Pilot.Close();Reply();Bench.Release();quitting=true;Wake();closeIn=3;','                '+mark0+'\n')
    return replace(text,'if(--closeIn==0)Application.Quit();','if(--closeIn==0){'+mark1+'Application.Quit();}')
def build(key,base,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    b=d/'builds'/slug(base);m=read(b/'manifest.json');p=e/'核验'/(slug(inventory)+'.json')
    must(read(b/'calls.json')['source']==sha(p)and sha(b/'bin/SkulGym.dll')==m['dll']==read(e/'核验/rebuild14.json')['comparison']['second'],'exact source')
    def overlay(folder):
        inject(folder,read(p))
        rewrite(folder/'src/AgentLink.cs',markers)
    f=make(key,overlay);z=read(f/'manifest.json')
    must(sorted(m['sources'])==sorted(z['sources'])and [k for k,v in m['sources'].items()if v!=z['sources'][k]]==['AgentLink.cs'],'scope')
    raw=b/'src/AgentLink.cs'
    must(m['sources'][raw.name]==sha(raw)and markers(raw.read_text(encoding='utf8'))==(f/'src/AgentLink.cs').read_text(encoding='utf8'),'two markers only')
    save(f/'scope.json',dict(generator=sha(Path(__file__)),reader=sha(here/'termination_review.py'),base=m['dll'],version=z['dll'],
         files=['AgentLink.cs'],instrument='Two debug log calls after the stop command enters the controller. No exception suppression.'))
def plan(key,build,reference,measured,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    b=d/'builds'/slug(build);scope=read(b/'scope.json')
    p=e/'work'/(slug(reference)+'.json');q=read(p)
    m=e/'核验'/(slug(measured)+'.json');v=read(m)
    must(time.time()<until<=time.time()+86400 and scope['generator']==sha(Path(__file__))and scope['reader']==sha(here/'termination_review.py'),'markers')
    must(v['phase']==q['phase']=='auto'and v['allowed']>=2 and v['protocol']==sha(p)and v['program']==scope['base']and
          scope['version']==sha(b/'bin/SkulGym.dll')and any('Quintessences.RunAction.OnDisable'in k for r in v['reports']for k in r['events']),'control')
    must(all(sha(here/k)==u for k,u in q['audit'].items()),'common admission rules')
    spec=copy.deepcopy(q);spec['audit'].update({k:sha(here/k)for k in ('termination_scope.py','termination_review.py','exception_context.py')})
    jobs=[];roles={}
    group=[z for z in schedule('auto',2)if z[0]=='castle']
    for i,(case,n,w)in enumerate(group):
        name=slug(f'{key}_{i:02d}_w{w}');jobs.append(job(name,case,n,w,build,'auto'));roles[name]=str(w)
        must(not(e/'实验'/name).exists(),'unique investigation')
    spec.update(issued=stamp(),until=until,jobs=jobs,roles=roles,allocation=group,versions={build:scope['version']},
        previous=dict(study=measured,identity=sha(m)),base=sha(p),change=sha(b/'scope.json'),
        purpose='Only locate native log events relative to two post-control shutdown markers. Initial ordinary castle, two launches per width. No rate, range, model, actor or outcome selection.')
    must(spec['settings']==params('auto'),'same observation')
    save(e/'work'/(slug(key)+'.json'),spec)
    print('FROZEN BOUNDARIES',group)
def review(key,verified,out):
    e=envroot('SKUL_EVIDENCE');spec=e/'work'/(slug(key)+'.json');p=read(spec)
    m=e/'核验'/(slug(verified)+'.json');v=read(m)
    must(v['protocol']==sha(spec)and all(sha(here/k)==h for k,h in p['audit'].items()),'closure')
    records=[];old=[]
    prev=e/'核验'/(p['previous']['study']+'.json')
    must(sha(prev)==p['previous']['identity'],'comparison drift')
    for src,target in [(v,records),(read(prev),old)]:
        for r in src['reports']:
            if r['case']!='castle':continue
            for lane in r['rows']:
                x=observe(e/'实验'/r['tag']/('slot%02d'%lane['slot']))
                must(x['digest']==lane['log']and x['completed']==1,'same terminal and log')
                target.append(x)
    data={}
    for name,items in [('earlier',old),('marked',records)]:
        data[name]=dict(total=counts(items),single=counts([v for v in items if v['slots']==1]),
             dual=counts([v for v in items if v['slots']==2]),records=items)
        print(name,dict(data[name]['total']['totals']),dict(data[name]['total']['boundaries']))
    save(e/'核验'/(slug(out)+'.json'),dict(protocol=sha(spec),source=sha(m),earlier=sha(prev),data=data,code=sha(Path(__file__)),
       valid=len(records)==6 and all(q['report']['bounded']for q in records),
       scope='Only the instrumented client logs have shutdown markers. An older event cannot be retrospectively dated with this experiment. A marker before the quit call does not prove that the call or shutdown caused the error.'))
if __name__=='__main__':
    if sys.argv[1]=='build':build(*sys.argv[2:5])
    else:review(*sys.argv[1:4])
