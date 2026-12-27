"""Read-only observation of Unity transition time, in the qualified interactive client.
Build, inputs and pilot are separate from every production or outcome study.
"""
from engine_run import *
from actor_query import checked,modify_driver
from build_probe import after,replace

BASE='queryplayer27b'
def methods():
    return {k:sha(here/k)for k in ('transition_study.py','transition_intervals.py','support/TransitionReads.cs.in',
        'actor_query.py','actor_query_trial.py','player_build.py','actor_review.py')}
def overlay(folder):
    s=(folder/'src/AgentLink.cs').read_text('utf8')
    s=after(s,'LiveObjects.Install(patches);','TransitionReads.Install(patches);')
    s=after(s,'ActorReceipt.Begin(instance,episodeFrame,room);','if(episodeFrame==0)TransitionReads.Open();')
    must(s.count('QueryAudit.Close();ActorReceipt.Close();')==2,'close points')
    s=s.replace('QueryAudit.Close();ActorReceipt.Close();','TransitionReads.Close();QueryAudit.Close();ActorReceipt.Close();')
    return {'AgentLink.cs':s.encode('utf8'),'TransitionReads.cs':(here/'support/TransitionReads.cs.in').read_bytes()}
def recheck(tag):
    d=envroot('SKUL_LAB');root=d/'builds'/slug(tag)
    base,x=checked(BASE);v=read(root/'manifest.json');proposed=overlay(base)
    expected={**x['sources'],**{k:hashlib.sha256(value).hexdigest()for k,value in proposed.items()}}
    must(v['diagnostic']==methods() and v['capture']==sha(base/'manifest.json')and
       v['sources']==expected=={k.name:sha(k)for k in (root/'src').glob('*.cs')}and
       v['dll']==sha(root/'bin/SkulGym.dll')and v['buildlog']==sha(root/'compile.log')and
       all(x[k]==v[k]for k in ('player','input','scope','controller','actor','callbacks','loader','sites'))and
       all(k.startswith('src/')or sha(root/k)==z for k,z in x['scope'].items()),'integrity')
    return root,v

def build(tag):
    d=envroot('SKUL_LAB');base,x=checked(BASE);dest=d/'builds'/slug(tag)
    delta=overlay(base);dest.mkdir();(dest/'src').mkdir()
    for key,digest in x['scope'].items():
        if key.startswith('src/'):continue
        path=dest/key;path.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(base/key,path)
        must(sha(path)==digest,'copy')
    for name in sorted(set(x['sources'])|set(delta)):
        if name in delta:(dest/'src'/name).write_bytes(delta[name])
        else:shutil.copyfile(base/'src'/name,dest/'src'/name)
    cmd=['pwsh.exe','-NoLogo','-NoProfile','-NonInteractive','-File',str(dest/'Build.ps1'),'-Game',str(d/'content')]
    result=subprocess.run(cmd,cwd=dest,creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=90)
    log=dest/'compile.log';log.write_bytes(result.stdout+result.stderr)
    if result.returncode:print(log.read_text('utf8',errors='replace')[-1140:]);raise ValueError('compiler')
    out=dict(x,sources={f.name:sha(f)for f in (dest/'src').glob('*.cs')},capture=sha(base/'manifest.json'),
        compiled=stamp(),buildlog=sha(log),dll=sha(dest/'bin/SkulGym.dll'),diagnostic=methods(),observed=sorted(delta))
    save(dest/'manifest.json',out)
    recheck(tag);print('BOUND',tag,out['dll'])

def modified(s):
    s=replace(modify_driver(s),'from actor_query import checked as recheck','from transition_study import recheck')
    s=replace(s,"LAB_QUERY=r['lookup']","LAB_QUERY=r['lookup'],LAB_TRANSITION_READS='audit'")
    return replace(s,'        detail(tag,i,store=True)',"""        evidence=detail(tag,i,store=True)
        must(evidence['passed'],'action or observation difference')""")

def deploy(name):
    e=envroot('SKUL_EVIDENCE');dest=e/'work'/slug(name)
    must(not dest.exists()and dest.resolve().parent==e/'work','folder')
    dest.mkdir();spec={}
    for p in [*here.glob('*.py'),*(here/'support').glob('*.in')]:
        k=p.relative_to(here).as_posix();f=dest/k;f.parent.mkdir(exist_ok=True,parents=True)
        if k=='actor_study.py':f.write_text(modified(p.read_text('utf8')),encoding='utf8',newline='\n')
        else:shutil.copyfile(p,f);must(sha(f)==sha(p),'copy')
        spec[k]=sha(f)
    save(dest/'clock-study.json',dict(base=sha(here/'actor_study.py'),files=spec))
    save(dest/'source.json',dict(created=stamp(),reference=dict(spec,**{'actor_study.py':sha(here/'actor_study.py')}),overlay={'actor_study.py':spec['actor_study.py']}))
    print('STAGED',len(spec))

def protocol(tag,app,prior):
    from actor_study import binding
    from actor_query_trial import scope
    e=envroot('SKUL_EVIDENCE');root,v=recheck(app)
    stages=read(here/'clock-study.json')
    must(stages['files']['actor_study.py']==sha(here/'actor_study.py') and
       all(stages['files'][k]==z for k,z in {**methods(),**binding()}.items()),'bounded caller')
    ref=None;work=[('tree',6000),('hero',12000)]
    if prior:
        f=e/'核验'/(slug(prior)+'_transitions.json');q=read(f)
        must(q['approved'] and q['previous']is None and q['program']==v['dll'] and
              q['method']==methods()and q['launch']==sha(here/'actor_study.py'),'calibration')
        ref=dict(tag=prior,proof=sha(f));work=[(s,38400)for s in ('castle','mirror','mirror','castle')]
    design=e/'基准/design02.json';x=read(design)
    return dict(build=app,controller=sha(e/'基准/controller.json'),design=sha(design),guard=dataclasses.asdict(Guard()),
        material=sha(root/'manifest.json'),code=binding(),player=v['player'],program=v['dll'],sources=scope(),
        previous=ref,trace=methods(),study=sha(e/'核验/actor_jobs26b_result.json'),scope='transitions',
        allocation=[dict(label=slug(f'{tag}_{i:02d}'),lookup='guarded',workers=1,batch=360,frames=n,case=c,
             initial=x['cases'][c])for i,(c,n)in enumerate(work)])
def plan(tag,app,expires,prior=None):
    p=envroot('SKUL_EVIDENCE')/'work'/(slug(tag)+'.json')
    must(time.time()+800<expires<=time.time()+86400 and not p.exists(),'expiry')
    v=protocol(tag,app,prior)
    save(p,dict(v,issued=stamp(),until=expires));print('ENROLLED',len(v['allocation']))
def active(tag):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');q=read(p)
    prior=q['previous'];v=protocol(tag,q['build'],prior['tag']if prior else None)
    must(q==dict(v,issued=q['issued'],until=q['until']),'study')
    return e,p,q

def review(tag):
    from actor_review import load_actor,audit
    from actor_query_trial import detail
    from transition_intervals import records,summarize
    import numpy as np
    e,p,q=active(tag);book=e/'work'/(tag+'-receipts')
    launch=sha(here/'actor_study.py')
    must(read(book/'protocol.json')['launcher']==launch and read(book/'protocol.json')['study']==sha(p),'start')
    summaries=[]
    for i,v in enumerate(q['allocation']):
        k=v['label'];s=audit(tag,i);z=detail(tag,i)
        must(s==read(book/(k+'.verified.json'))and z==read(book/(k+'.query.json')),'measurement')
        f=e/'实验'/k/'slot01';file=f/'transition-reads.bin'
        m,h,w,_=load_actor(f)
        must(read(f.parent/'manifest.json')['options']['extra']['LAB_TRANSITION_READS']=='audit','observer')
        summary=summarize(records(file.read_bytes()),int(m['unity'][0]),np.r_[m['before'],m['end'][-1]]/h,m['globalDt']==0)
        summaries.append(dict(case=v['case'],measurement=z,reader=sha(file),cost=s['safety'],inspect=summary))
        print(k,z['passed'],summary['counts'],summary['long_spans'],summary['long_median'],summary['frozen_covered'],summary['paused'])
    result=dict(previous=q['previous'],program=q['program'],launch=launch,method=methods(),approved=all(
       t['measurement']['passed'] and t['measurement']['terminal']!='stop' for t in summaries),assignment=sha(p),rows=summaries,
       scope='Read-only, exact call-site scope. A zero count is not transition evidence. Wall endpoints approximate the Unity sample interval.')
    f=e/'核验'/(tag+'_transitions.json')
    if f.exists():must(read(f)==result,'repeat')
    else:save(f,result)
if __name__=='__main__':
    if sys.argv[1]=='build':build(sys.argv[2])
    elif sys.argv[1]=='deploy':deploy(sys.argv[2])
    elif sys.argv[1]=='plan':plan(*sys.argv[2:4],float(sys.argv[4]),*sys.argv[5:])
    else:review(sys.argv[1])
