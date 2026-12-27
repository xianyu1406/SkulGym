"""Versioned source overlays for a finite observer or prescribed-input study.

The proven native save and resource guards and separate actor driver stay intact.
All external applications are created by the same admission routines.
"""
from engine_run import *
from build_probe import replace,after,before
from actor_query import checked,modify_driver
from transition_study import BASE

def definition(mode):
    if mode=='interval':
        import interval_trial as impl
    elif mode=='motor':
        import motor_trial as impl
    else:raise ValueError('unsupported experiment')
    return impl

def methods(mode):
    names=('player_overlay.py','actor_query.py','actor_query_trial.py',
          'player_build.py','actor_review.py','transition_study.py',*definition(mode).FILES)
    return {k:sha(here/k)for k in names}

def recheck(tag):
    d=envroot('SKUL_LAB');dest=d/'builds'/slug(tag);out=read(dest/'manifest.json')
    base,x=checked(BASE);role=out['role'];proposal=definition(role).edit(base)
    expected={**x['sources'],**{k:hashlib.sha256(value).hexdigest()for k,value in proposal.items()}}
    must(out['observer']==methods(role),'study code')
    must(out['foundation']==sha(base/'manifest.json')and out['sources']==expected==
         {f.name:sha(f)for f in (dest/'src').glob('*.cs')}and out['dll']==sha(dest/'bin/SkulGym.dll')and
         out['buildlog']==sha(dest/'compile.log')and all(x[k]==out[k]for k in ('player','scope','sites','input','controller','actor','callbacks','loader'))
         and all(k.startswith('src/') or sha(dest/k)==v for k,v in x['scope'].items()),'overlay')
    return dest,out
def build(tag,role):
    d=envroot('SKUL_LAB');src,x=checked(BASE);dest=d/'builds'/slug(tag)
    delta=definition(role).edit(src)
    must(set(delta)==set(definition(role).TARGETS)and dest.resolve()==dest and not dest.exists(),'edits')
    dest.mkdir();(dest/'src').mkdir()
    for name,mark in x['scope'].items():
        if name.startswith('src/'):continue
        f=dest/name;f.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(src/name,f);must(sha(f)==mark,'copy')
    for name in sorted(set(x['sources'])|set(delta)):
        if name in delta:(dest/'src'/name).write_bytes(delta[name])
        else:shutil.copyfile(src/'src'/name,dest/'src'/name)
    result=subprocess.run(['pwsh.exe','-NoLogo','-NoProfile','-NonInteractive','-File',str(dest/'Build.ps1'),
        '-Game',str(d/'content')],cwd=dest,creationflags=subprocess.CREATE_NO_WINDOW,capture_output=True,timeout=90)
    notes=dest/'compile.log';notes.write_bytes(result.stdout+result.stderr)
    if result.returncode:print(notes.read_text('utf8',errors='replace')[-1196:]);raise ValueError('compiler')
    out=dict(x,sources={f.name:sha(f)for f in (dest/'src').glob('*.cs')},foundation=sha(src/'manifest.json'),role=role,
        compiled=stamp(),buildlog=sha(notes),dll=sha(dest/'bin/SkulGym.dll'),observer=methods(role),edits=sorted(delta))
    save(dest/'manifest.json',out);recheck(tag);print('BUILT',tag,out['dll'])
def adapter(s):
    s=replace(modify_driver(s),'from actor_query import checked as recheck','from player_overlay import recheck,settings')
    s=replace(s,"extra=dict(LAB_ACTOR_RECEIPT='1',LAB_CALLBACKS='1',LAB_QUERY=r['lookup'])","extra=settings(s,r,e)")
    return replace(s,"'actor_query.py','actor_query_trial.py','player_build.py'","'player_overlay.py','actor_query.py','actor_query_trial.py','player_build.py'")
def deploy(name):
    e=envroot('SKUL_EVIDENCE');dest=e/'work'/slug(name)
    must(not dest.exists() and dest.resolve().parent==e/'work','new path')
    dest.mkdir();original={};changes={}
    for p in [*here.glob('*.py'),*(here/'support').glob('*.in')]:
        k=p.relative_to(here).as_posix();original[k]=sha(p);f=dest/k;f.parent.mkdir(exist_ok=True,parents=True)
        if k=='actor_study.py':
            f.write_text(adapter(p.read_text('utf8')),encoding='utf8',newline='\n');changes[k]=sha(f)
        else:shutil.copyfile(p,f);must(sha(f)==sha(p),'mirror')
    save(dest/'source.json',dict(created=stamp(),reference=original,overlay=changes))
    print('STAGED',len(original))
def settings(s,r,e):
    impl=definition(s['role'])
    must(s['methods']==methods(s['role'])and r in s['allocation']and r['lookup']=='guarded','options')
    extra=impl.switches(s,r,e)
    must(all(key in impl.ENVIRONMENT for key in extra),'scope')
    return dict(LAB_ACTOR_RECEIPT='1',LAB_CALLBACKS='1',LAB_QUERY='guarded',**extra)
def spec(tag,app,stage,prior,write):
    from actor_study import binding
    from actor_query_trial import scope
    e=envroot('SKUL_EVIDENCE');root,v=recheck(app);role=v['role']
    tasks,design=definition(role).inputs(e,slug(tag),stage,prior,write)
    must(1<=len(tasks)<=16,'bounded applications')
    base=e/'基准/design02.json';scenarios=read(base)['cases']
    return dict(build=app,role=role,stage=stage,controller=sha(e/'基准/controller.json'),design=sha(base),
        guard=dataclasses.asdict(Guard()),material=sha(root/'manifest.json'),code=binding(),player=v['player'],
        program=v['dll'],sources=scope(),prior=prior,methods=methods(role),study=sha(e/'核验/actor_jobs26b_result.json'),
        scope='single-client-'+role,parameters=design,tag=tag,
        allocation=[dict(label=slug(f'{tag}_{i:02d}'),lookup='guarded',workers=1,batch=360,frames=n,case=c,
        variant=a,initial=scenarios[c])for i,(c,n,a)in enumerate(tasks)])
def plan(tag,app,stage,until,prior=None):
    p=envroot('SKUL_EVIDENCE')/'work'/(slug(tag)+'.json')
    must(time.time()+1200<until<=time.time()+86400 and not p.exists(),'unused')
    v=spec(tag,app,stage,prior,True)
    for r in v['allocation']:settings(v,r,p.parent.parent)
    save(p,dict(v,issued=stamp(),until=until));print('REGISTERED',tag,len(v['allocation']),v['role'])
def checked_plan(tag):
    e=envroot('SKUL_EVIDENCE');p=e/'work'/(slug(tag)+'.json');q=read(p)
    v=spec(tag,q['build'],q['stage'],q['prior'],False)
    must(q==dict(v,issued=q['issued'],until=q['until']),'protocol')
    return e,p,q
def review(tag):
    from actor_query_trial import detail
    from actor_review import load_actor,audit
    e,p,q=checked_plan(tag);book=e/'work'/(tag+'-receipts');role=q['role'];impl=definition(role)
    launch=sha(here/'actor_study.py')
    must(read(book/'protocol.json')['launcher']==launch and read(book/'protocol.json')['study']==sha(p),'start')
    rows=[]
    for i,v in enumerate(q['allocation']):
        k=v['label'];s=audit(tag,i);z=detail(tag,i);f=e/'实验'/k/'slot01'
        must(s==read(book/(k+'.verified.json'))and z==read(book/(k+'.query.json'))and
            read(f.parent/'manifest.json')['options']['extra']==settings(q,v,e),'recheck')
        a=impl.measure(v,f,load_actor(f),q)
        rows.append(dict(label=k,arm=v['variant'],case=v['case'],measurement=z,resources=s['safety'],data=a))
    summary=impl.conclude(e,q,rows)
    valid=all(r['measurement']['passed']and r['measurement']['terminal']!='stop'for r in rows)
    obj=dict(program=q['program'],role=role,stage=q['stage'],source=sha(p),launch=launch,code=q['methods'],
             rows=rows,summary=summary,technical=valid,extend=bool(valid and summary['extend']))
    out=e/'核验'/(tag+'_'+role+'.json')
    if out.exists():must(json.loads(json.dumps(obj))==read(out),'replay')
    else:save(out,obj)
    print('VERIFIED',tag,valid,obj['extend'])
if __name__=='__main__':
    if sys.argv[1]=='build':build(*sys.argv[2:4])
    elif sys.argv[1]=='deploy':deploy(sys.argv[2])
    elif sys.argv[1]=='plan':plan(*sys.argv[2:5],float(sys.argv[5]),*sys.argv[6:])
    else:review(sys.argv[1])
