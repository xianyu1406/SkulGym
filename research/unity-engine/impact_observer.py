"""Read already-populated player fields. Build an isolated, optional experiment only."""
from actor_query import checked,modify_driver,RAW
from engine_run import *
from build_probe import after,replace
import csv
OLD='queryplayer27b'
def code():
    return {n:sha(here/n)for n in ('impact_observer.py','impact_trial.py','action_windows.py','contact_signal.py',
       'contact_intervals.py','actor_query.py','actor_query_trial.py','actor_pairs.py','actor_review.py','actor_study.py',
       'engine_run.py','early_warning.py','capacity.py','resources.py','real_capacity.py','player_build.py',
       'build_probe.py','support/ImpactOpportunity.cs.in')}
def recalibrate(s):
    t=modify_driver(s)
    t=replace(t,'from actor_query import checked as recheck','from impact_observer import audit as recheck')
    t=replace(t,'from actor_query_trial import detail','from impact_trial import detail')
    t=replace(t,"'actor_query.py','actor_query_trial.py'","'impact_observer.py','impact_trial.py','support/ImpactOpportunity.cs.in','actor_query.py','actor_query_trial.py'")
    t=replace(t,"LAB_QUERY=r['lookup']","LAB_QUERY=r['lookup'],LAB_OPPORTUNITY='observe'")
    return t
def stage(label):
    dest=envroot('SKUL_LAB')/'temp'/slug(label)
    must(not dest.exists()and dest.resolve()==dest,'unused')
    dest.mkdir();changed={};original={}
    for p in list(here.glob('*.py'))+list((here/'support').glob('*.in')):
        k=p.relative_to(here).as_posix();out=dest/k;out.parent.mkdir(exist_ok=True)
        original[k]=sha(p)
        if k=='actor_study.py':
            out.write_text(recalibrate(p.read_text(encoding='utf8')),encoding='utf8',newline='\n')
            changed[k]=sha(out)
        else:shutil.copyfile(p,out);must(sha(out)==original[k],'source')
    must(list(changed)==['actor_study.py'],'only dispatch')
    save(dest/'observation.json',dict(at=stamp(),changed=changed,original=original))
    print('STAGED',label,changed)
def signature():
    p=here/'observation.json';s=read(p);x=code()
    must(all(v==s['changed'].get(k,s['original'][k])for k,v in x.items()),'code')
    return dict(stage=sha(p),source=x)
def search(root):
    f=root/'src/AgentLink.cs';s=f.read_text(encoding='utf-8-sig')
    s=after(s,'ActorReceipt.Open();','ImpactOpportunity.Open(Environment.GetEnvironmentVariable("PILOT_LOG"));')
    s=after(s,'ActorReceipt.Planned(mask,s);','ImpactOpportunity.Store(s,mask);')
    must(s.count('ActorReceipt.Close();')==2,'exit')
    s=s.replace('ActorReceipt.Close();','ImpactOpportunity.Close();ActorReceipt.Close();')
    return {'AgentLink.cs':s.encode('utf8'),'ImpactOpportunity.cs':(here/'support/ImpactOpportunity.cs.in').read_bytes()}
def build(name):
    old,x=checked(OLD);d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');new=d/'builds'/slug(name)
    sig=signature()
    must(new.resolve()==new and not new.exists()and read(e/'核验/lookup_stages27_queries.json')['passed'],'source')
    delta=search(old)
    new.mkdir()
    for k in x['scope']:
        if k.startswith('src/'):continue
        p=new/k;p.parent.mkdir(exist_ok=True,parents=True);shutil.copyfile(old/k,p);must(sha(p)==x['scope'][k],'same actor')
    (new/'src').mkdir()
    for k in sorted(set(x['sources'])|set(delta)):
        p=new/'src'/k
        if k in delta:p.write_bytes(delta[k])
        else:shutil.copyfile(old/'src'/k,p)
    cmd=['pwsh.exe','-NoProfile','-NoLogo','-NonInteractive','-File',str(new/'Build.ps1'),'-Game',str(d/'content')]
    r=subprocess.run(cmd,cwd=new,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
    (new/'build.log').write_bytes(r.stdout+r.stderr)
    if r.returncode:
        print((r.stdout+r.stderr).decode('gbk','replace')[-1000:]);raise ValueError('build')
    info={**x,'sources':{t.name:sha(t)for t in (new/'src').glob('*.cs')},'dll':sha(new/'bin/SkulGym.dll'),
         'compiled':stamp(),'buildlog':sha(new/'build.log'),'delta':sorted(delta),'instrument':sig,'baseline':sha(old/'manifest.json')}
    save(new/'manifest.json',info);audit(name);print('BUILT',info['dll'])
def audit(name):
    old,x=checked(OLD);d=envroot('SKUL_LAB');new=d/'builds'/slug(name);v=read(new/'manifest.json')
    changes=search(old)
    must(v['instrument']==signature()and v['baseline']==sha(old/'manifest.json')and
      all(v[k]==x[k]for k in ('scope','input','player','controller','actor','callbacks'))and
      v['dll']==sha(new/'bin/SkulGym.dll')and sha(new/'build.log')==v['buildlog'],'overlay')
    must(v['sources']=={**x['sources'],**{k:hashlib.sha256(content).hexdigest()for k,content in changes.items()}}==
         {t.name:sha(t)for t in (new/'src').glob('*.cs')} and
         all(k.startswith('src/')or sha(new/k)==h for k,h in x['scope'].items()),'unchanged actors')
    return new,v
if __name__=='__main__':
    if sys.argv[1]=='stage':stage(sys.argv[2])
    elif sys.argv[1]=='build':build(sys.argv[2])
