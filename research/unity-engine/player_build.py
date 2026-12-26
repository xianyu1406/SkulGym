"""Copy the independent player verbatim into a fresh private build, then add measurement only.
This source is not the frozen controller or the outcome-study policy.
"""
from engine_run import *
from build_probe import replace,after,before

def identity():
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    p=e.parent/'小骨实战/原版加速与自主玩家26/source.json'
    src=read(p)
    must(src['reference']==sha(e/'基准/controller.json')and src['branch']=='codex/skul-autonomous-v2','research provenance')
    return d/'gym-player',p,src

def source_check():
    repo,p,s=identity()
    def local(*args):
        return subprocess.check_output(['git','-C',str(repo),*args],creationflags=subprocess.CREATE_NO_WINDOW).decode('utf8').strip()
    must(local('branch','--show-current')==s['branch']and local('rev-parse','HEAD')==s['head']and
         not local('status','--porcelain','--','SkulPilot'),'worktree changed')
    for k,v in s['digests'].items():
        f=repo/k
        must(f.resolve()==f and f.is_relative_to(repo/'SkulPilot')and sha(f)==v,'player intake '+f.name)
    return repo,p,s

def meter(s):
    s=before(s,'        void Awake() {','        void FixedUpdate(){ActorReceipt.Fixed();}\n')
    s=after(s,'Setup.Validate(command,caps);Profile.configuring=command;','ActorReceipt.Open();')
    s=before(s,'            var s=Sensors.Read(Level,episodeFrame,room,outcome);','            ActorReceipt.Begin(instance,episodeFrame,room);\n')
    s=before(s,'            mask=Pilot.Plan(s);','            ActorReceipt.Sensed(s);\n')
    s=after(s,'            mask=Pilot.Plan(s);','ActorReceipt.Planned(mask,s);')
    s=after(s,'            Pilot.Record(s,mask);','ActorReceipt.Issued();')
    s=after(s,'                episodeFrame++;','if(command.op=="auto")ActorReceipt.End(episodeFrame,room);')
    s=before(s,'Pilot.Close();Reply();quitting=true;','ActorReceipt.Close();')
    return after(s,'void OnApplicationQuit(){','ActorReceipt.Close();')

def compile_variant(tag):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');folder=d/'builds'/slug(tag)
    repo,p,s=source_check()
    must(folder.resolve()==folder and not folder.exists(),'new dev overlay')
    folder.mkdir()
    scope={}
    for k,value in s['digests'].items():
        r=Path(k).relative_to('SkulPilot')
        if r.as_posix()!='Build.ps1'and not(r.parts[0]=='src'and r.suffix=='.cs')and not r.parts[0]=='models':continue
        path=folder/r;path.parent.mkdir(parents=True,exist_ok=True)
        must(path.resolve()==path and path.is_relative_to(folder)and not path.exists(),'output collision')
        shutil.copyfile(repo/k,path);must(sha(path)==value,'byte identity')
        scope[r.as_posix()]=value
    must(set(q.name for q in (repo/'SkulPilot/src').glob('*.cs'))==set(q.name for q in(folder/'src').glob('*.cs')),'compilation units')
    for k in ('pilot/client.py','pilot/career.py','pilot/options.py','pilot/config.py','src/AgentLink.cs','Build.ps1'):
        must(sha(d/'stage9b'/k)==s['digests']['SkulPilot/'+k],'unchanged transport')
    link=folder/'src/AgentLink.cs'
    src=link.read_text('utf-8-sig')
    must('void FixedUpdate('not in src and 'ActorReceipt'not in src,'no existing observer')
    link.write_text(meter(src),encoding='utf8',newline='\n')
    for name in ('ActorReceipt','CallbackWatch'):
        dest=folder/'src'/(name+'.cs')
        must(not dest.exists(),'source collision');shutil.copyfile(here/'support'/(name+'.cs.in'),dest)
    for key,z in scope.items():
        if key!='src/AgentLink.cs':must(sha(folder/key)==z,'player decisions and models')
    cmd=['pwsh.exe','-NoLogo','-NoProfile','-NonInteractive','-File',str(folder/'Build.ps1'),'-Game',str(d/'content')]
    r=subprocess.run(cmd,cwd=folder,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW,timeout=90)
    (folder/'compile.log').write_bytes(r.stdout+r.stderr)
    if r.returncode:print((r.stdout+r.stderr).decode('utf8',errors='replace')[:1600]);raise RuntimeError('compilation')
    program=folder/'bin/SkulGym.dll';parts={q.name:sha(q)for q in (folder/'src').glob('*.cs')}
    cfg=dict(controller=sha(e/'基准/controller.json'),sources=parts,dll=sha(program),buildlog=sha(folder/'compile.log'),
         player=s['head'],input=sha(p),scope=scope,loader=sha(Path(__file__)),actor=sha(here/'support/ActorReceipt.cs.in'),
         callbacks=sha(here/'support/CallbackWatch.cs.in'),compiled=stamp(),delta=['AgentLink.cs','ActorReceipt.cs','CallbackWatch.cs'])
    save(folder/'manifest.json',cfg)
    print('COMPILED',tag,s['head'],len(parts),cfg['dll'])

def recheck(tag):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');_,p,s=identity()
    root=d/'builds'/slug(tag);v=read(root/'manifest.json')
    must(v['controller']==sha(e/'基准/controller.json')and v['input']==sha(p)and s['head']==v['player']and
         v['loader']==sha(Path(__file__))and v['actor']==sha(here/'support/ActorReceipt.cs.in')and
         v['callbacks']==sha(here/'support/CallbackWatch.cs.in')and v['dll']==sha(root/'bin/SkulGym.dll'),'versions')
    must({q.name:sha(q)for q in (root/'src').glob('*.cs')}==v['sources'],'sealed program')
    for k,h in v['scope'].items():
        must(s['digests']['SkulPilot/'+k]==h and (k=='src/AgentLink.cs'or sha(root/k)==h),'model and actor')
    return root,v
if __name__=='__main__':compile_variant(sys.argv[1])
