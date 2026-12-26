"""One controlled change to the independent player: how existing queries find active objects.
The sampled path only runs in fresh private engineering processes. No changes to
the deployed player, game, model, decisions, query frequency, timer or controls.
"""
from player_build import recheck,source_check
from engine_run import *
import re,csv
from collections import Counter
from build_probe import after,before,replace

RAW='playerverify26b'
EXPECTED={'Field':4,'SceneSurvey':4,'LiveObjects':3,'Menus':2,'Rescues':2,'Boss':1,'Explore':1,
          'Protection':1,'QuestWalk':1,'Sustain':1,'Targets':1,'TelegraphLog':1,'WitchStudy':1}
def replace_queries(s,caller):
    n=0
    def swap(m):
        nonlocal n
        part,arg=m.groups()
        if arg=='true':return m[0]
        n+=1
        return 'QueryAudit.Of'+(part or '')+'('+(arg+','if arg else '')+'"'+caller+'")'
    s=re.sub(r'(?:U|UnityEngine\.Object)\.FindObjectsOfType(<[^>()]+>)?\(([^()]*)\)',swap,s)
    return s,n
def hook(s):
    must(s.count('internal static UnityEngine.SceneManagement.Scene HostScene { get { return instance.gameObject.scene; } }')==1,'existing host scene')
    s=after(s,'ActorReceipt.Open();','QueryAudit.Prepare(Environment.GetEnvironmentVariable("PILOT_LOG"),0);')
    s=after(s,'ActorReceipt.Begin(instance,episodeFrame,room);','QueryAudit.Start(episodeFrame,room);')
    must(s.count('ActorReceipt.Close();')==2,'two exit points')
    return s.replace('ActorReceipt.Close();','QueryAudit.Close();ActorReceipt.Close();')
def query_source(s):
    s=replace(s,'static class QueryAudit','static partial class QueryAudit')
    s=before(s,'            if(mode=="off")return;','            if(mode=="dual"||mode=="guarded"){OpenPolicy(folder,generation);return;}\n')
    s=after(s,'internal static void Close(){','WritePolicy();')
    s=after(s,'Of<T>(string source)where T:U {','\n            if(enabled)return Search<T>(typeof(T),source,false);')
    return after(s,'Of(Type kind,string source){','\n            if(enabled)return Search<U>(kind,source,true);')
def sources():
    return {q:sha(here/q)for q in ['actor_query.py','player_build.py','build_probe.py','support/QueryAudit.cs.in','support/QueryPolicy.cs.in']}
def overlay(src):
    delta={};counts={}
    for f in sorted(src.glob('*.cs')):
        original=f.read_text('utf-8-sig');s,num=replace_queries(original,f.stem)
        if num:counts[f.stem]=num
        if f.stem=='AgentLink':s=hook(s)
        if s!=original:delta[f.name]=s.encode('utf8')
    must(counts==EXPECTED,'sites '+str(counts))
    for name in ('QueryAudit','QueryPolicy'):
        s=(here/'support'/(name+'.cs.in')).read_text('utf-8-sig')
        if name=='QueryAudit':s=query_source(s)
        delta[name+'.cs']=s.encode('utf8')
    return delta
def compile_query(tag):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    _,_,s=source_check();original,x=recheck(RAW);dest=d/'builds'/slug(tag)
    must(x['player']==s['head']and not dest.exists(),'new overlay')
    delta=overlay(original/'src');dest.mkdir();(dest/'src').mkdir()
    for k in x['scope']:
        if k.startswith('src/'):continue
        out=dest/k;out.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(original/k,out)
        must(sha(out)==x['scope'][k],'copy')
    for name in sorted(set(x['sources'])|set(delta)):
        out=dest/'src'/name
        if name in delta:out.write_bytes(delta[name])
        else:shutil.copyfile(original/'src'/name,out)
    cmd=['pwsh.exe','-NoLogo','-NoProfile','-NonInteractive','-File',str(dest/'Build.ps1'),'-Game',str(d/'content')]
    r=subprocess.run(cmd,cwd=dest,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=90)
    (dest/'compile.log').write_bytes(r.stdout+r.stderr)
    if r.returncode:print((r.stdout+r.stderr).decode('utf8','replace')[-1360:]);raise RuntimeError('build failed')
    m={**x,'sources':{f.name:sha(f)for f in (dest/'src').glob('*.cs')},'dll':sha(dest/'bin/SkulGym.dll'),
       'buildlog':sha(dest/'compile.log'),'compiled':stamp(),'delta':sorted(delta),'methods':sources(),
       'reference':sha(original/'manifest.json'),'sites':EXPECTED}
    save(dest/'manifest.json',m);checked(tag);print('QUERY',tag,m['dll'],len(m['sources']),sum(EXPECTED.values()))
def checked(tag):
    d=envroot('SKUL_LAB');root=d/'builds'/slug(tag);m=read(root/'manifest.json');original,x=recheck(RAW)
    must(m['methods']==sources()and m['reference']==sha(original/'manifest.json')and m['sites']==EXPECTED and
         all(m[k]==x[k]for k in ('input','player','scope','controller','actor','callbacks','loader'))and
         m['dll']==sha(root/'bin/SkulGym.dll')and m['buildlog']==sha(root/'compile.log'),'query identity')
    changes=overlay(original/'src')
    expected={**x['sources'],**{k:hashlib.sha256(b).hexdigest()for k,b in changes.items()}}
    must(sorted(changes)==m['delta']and expected==m['sources']=={f.name:sha(f)for f in (root/'src').glob('*.cs')},'exact overlay')
    must(all(k.startswith('src/')or sha(root/k)==v for k,v in x['scope'].items()),'models')
    return root,m
def modify_driver(s):
    s=after(s,'from player_build import *','\nfrom actor_query import checked as recheck')
    s=replace(s,"'player_build.py','actor_study.py'","'actor_query.py','actor_query_trial.py','player_build.py','actor_study.py'")
    s=replace(s,"extra=dict(LAB_ACTOR_RECEIPT='1',LAB_CALLBACKS='1')","extra=dict(LAB_ACTOR_RECEIPT='1',LAB_CALLBACKS='1',LAB_QUERY=r['lookup'])")
    s=after(s,"        v=audit(tag,i);save(book/(k+'.verified.json'),v)", """
        from actor_query_trial import detail
        detail(tag,i,store=True)""")
    return s
def deploy(name):
    d=envroot('SKUL_LAB');dest=d/'temp'/slug(name)
    must(not dest.exists()and dest.resolve()==dest,'new stage')
    dest.mkdir();baseline={};modified={}
    for f in list(here.glob('*.py'))+list((here/'support').glob('*.in')):
        r=f.relative_to(here);q=dest/r;q.parent.mkdir(exist_ok=True,parents=True)
        if f.name=='actor_study.py':
            q.write_text(modify_driver(f.read_text(encoding='utf8')),encoding='utf8',newline='\n')
            modified[r.as_posix()]=sha(q)
        else:shutil.copyfile(f,q);must(sha(q)==sha(f),'copy')
        baseline[r.as_posix()]=sha(f)
    must(list(modified)==['actor_study.py'],'single adapter')
    save(dest/'source.json',dict(created=stamp(),reference=baseline,overlay=modified))
    print('STAGED',len(baseline),modified)
if __name__=='__main__':
    if sys.argv[1]=='build':compile_query(sys.argv[2])
    elif sys.argv[1]=='stage':deploy(sys.argv[2])
