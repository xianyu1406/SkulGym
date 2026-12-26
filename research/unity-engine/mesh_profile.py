"""Is the previous emission a plausible substitute? Check necessary conditions and change nothing."""
from engine_run import *
from canvas_probe import append,settings,phases,KEY,amounts,Trace,service,delivery,lane,SITES
from build_probe import make,replace,after,before
from build_cadence import rewrite
from collections import Counter,defaultdict
import csv

FAMILY='UnityEngine.UI.Image.OnPopulateMesh'
LABELS=('first','large','differentLength','position','texture','color','compatible')
def meter(s):
    must(SITES[8][:2]==('UnityEngine.UI.Image','OnPopulateMesh'),'target')
    s=after(s,'output=Path.Combine(home,"canvas.tsv");','MeshWitness.Open(home);')
    s=before(s,'            output=null;','            MeshWitness.Close();\n')
    return replace(s,'static void End8(long __state){End(8,__state);}',
           'static void End8(Component __instance,UnityEngine.UI.VertexHelper toFill,long __state){End(8,__state);MeshWitness.Read(__instance,toFill,__state);}')
def instrument(folder,sites):
    append(folder,sites);src=folder/'src'
    # The vertex layout is exported by this Unity module, not by the UI facade.
    rewrite(folder/'Build.ps1',lambda z:replace(z,"'UnityEngine.UIModule')","'UnityEngine.UIModule','UnityEngine.TextRenderingModule')"))
    rewrite(src/'CanvasCost.cs',meter)
    shutil.copyfile(here/'support/MeshWitness.cs.in',src/'MeshWitness.cs')
def build(tag,prior,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');q=e/'核验'/(slug(inventory)+'.json')
    b=d/'builds'/slug(prior);s=read(b/'manifest.json');claims=read(e/'核验/ui_cost_review25.json')
    must(claims['program']==s['dll']==sha(b/'bin/SkulGym.dll')and claims['observations_complete']and
          read(q)['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'preceding audit')
    dest=make(tag,lambda folder:instrument(folder,read(q)));x=read(dest/'manifest.json')
    diff=sorted(k for k,v in x['sources'].items()if s['sources'].get(k)!=v)
    must(diff==['CanvasCost.cs','MeshWitness.cs']and set(s['sources'])<=set(x['sources']),'observation only')
    library=next(p for p in (d/'content/2020.3.34/UnityEngine.TextRenderingModule.dll',d/'content/Skul_Data/Managed/UnityEngine.TextRenderingModule.dll')if p.is_file())
    save(dest/'geometry.json',dict(program=x['dll'],reference=s['dll'],modified=diff,creator=sha(Path(__file__)),
         build_recipe=sha(dest/'Build.ps1'),vertex_library=sha(library),
         template=sha(here/'support/MeshWitness.cs.in'),previous=sha(e/'核验/ui_cost_review25.json')))
def plan(key,program,until):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');f=d/'builds'/slug(program)/'geometry.json';s=read(f)
    must(time.time()<until<=time.time()+86400 and sha(f.parent/'bin/SkulGym.dll')==s['program']and s['creator']==sha(Path(__file__)),'scope')
    jobs=[];roles={}
    for i,(case,n)in enumerate([('tree',7200),('castle',120000),('mirror',72000)]):
        k=slug(key+'_'+str(i));roles[k]=case
        jobs.append([k,'--build',program,'--mode','auto','--case',case,'--frames',str(n),'--threads','1','--batch','960','--extra',json.dumps(settings(True),separators=(',',':'))])
    save(e/'work'/(slug(key)+'.json'),dict(issued=stamp(),until=until,driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),
        capacity=sha(here/'capacity.py'),versions={program:s['program']},jobs=jobs,roles=roles,design=sha(e/'基准/design02.json'),witness=sha(f),
        audit={n:sha(here/n)for n in ('mesh_profile.py','canvas_probe.py','support/MeshWitness.cs.in','service_review.py','split_review.py')},
        purpose='Read-only necessary conditions for reusing a previous image output on the same live component. Never reuse, change a vertex or remove an event. Keep only aggregate counts, elapsed ticks and comparison failures. Do not export game geometry.'))
    print('FROZEN',len(jobs))
def summary(rows):
    counts=Counter();micro=Counter();wall=0.;inputs=0;probe=0.
    for x in rows:
        wall+=x['elapsed'];inputs+=x['frames'];probe+=x['probe']
        for key,v in x['observed'].items():counts[key]+=v['calls'];micro[key]+=v['ticks']*1e6/v['frequency']
    n=sum(counts.values());seconds=sum(micro.values())*1.e-6
    # Treat every unclassifiable entry as reusable and ignore lookup cost. Not a deployment recommendation.
    unknown=('first','large')
    potential=sum(micro[k]for k in (*unknown,'compatible'))*1e-6
    return dict(counts=counts,us=micro,calls=n,calculated=seconds,probe=probe,elapsed=wall,n_inputs=inputs,
        unclassified=sum(counts[k]for k in unknown),limited_match=counts['compatible'],
        optimistic_time_fraction=potential/wall,optimistic_speed_clamped=wall/(wall-potential)if wall>potential else None)
def read_session(e,key,program):
    h=e/'实验'/slug(key);slot=h/'slot01';t=Trace(slot)
    x,_=service(h);d=delivery(t);log=lane(slot,1,False)
    must(x['programs']==[program]and x['callback_count']==t.num and not t.facts()['checks']['proposed_diff']and
         t.spec['options']['mode']=='auto'and t.spec['options']['extra']==settings(True),'program and controls')
    z=phases(slot/'loop-000.tsv',t.num,t.frequency);c=amounts(slot/'canvas.tsv',z,t.frequency)
    found=next(r for r in c['raw']if r['method']==FAMILY)
    path=slot/'mesh.tsv'
    with path.open(encoding='utf-8-sig')as f:
        data={r['bucket']:{k:int(v)for k,v in r.items()if k!='bucket'}for r in csv.DictReader(f,delimiter='\t')}
    must(tuple(data.keys())==LABELS and all(v['frequency']==t.frequency and v['calls']>=0 and v['ticks']>=0 for v in data.values()),'table')
    flags=dict(uncounted=found['calls']-sum(v['calls']for v in data.values()),errors=max(r['errors']for r in data.values()),
         nested=len(c['problems']),query=x['sentinels']['query_faults'],pressure=x['resources']['pressure'],stalled=log['metrics']['stalled'],
         inputs=sum(v for k,v in d.items()if not k.startswith('raw_')))
    return dict(name=key,case=x['case'],frames=t.num,terminal=t.end['terminal'],measured=found,observed=data,
       resource=x['resources']['peak_private']['1'],elapsed=x['wall_active'],probe=data['first']['observe']/t.frequency,issues=flags,
       evidence=sha(path),canvas=sha(slot/'canvas.tsv'),loop=sha(slot/'loop-000.tsv'),incidents=log['types'])
def review(tag,out):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');s=read(p)
    must(all(sha(here/k)==v for k,v in s['audit'].items()),'frozen program')
    rows=[read_session(e,q[0],next(iter(s['versions'].values())))for q in s['jobs']]
    for r in rows:print(r['name'],r['frames'],r['issues'],summary([r])['counts'])
    totals=summary(rows[1:]);failed=[q['name']for q in rows if any(q['issues'].values())]
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(p),code=sha(Path(__file__)),observations=rows,autonomous_long=totals,unqualified=failed,
       scope='Compare against the previous buffered output of the same component only. Missing/evicted and oversized geometry is unclassified. Compatible counts do not guarantee identical order, indices, secondary attributes, material or callback side effects.'))
    print('UPPER',totals['calls'],totals['limited_match'],totals['optimistic_time_fraction'],failed)
if __name__=='__main__':
    a=sys.argv
    if a[1]=='build':build(*a[2:5])
    elif a[1]=='plan':plan(a[2],a[3],float(a[4]))
    else:review(*a[1:3])
