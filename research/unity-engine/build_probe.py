"""Prepare a separate, pinned overlay. Never write a game, frozen file or existing build."""
from engine_run import *
import shutil
def replace(s,old,new):
    must(s.count(old)==1,'source anchor '+old[:95]+' occurs '+str(s.count(old)))
    return s.replace(old,new,1)
def after(s,k,end):return replace(s,k,k+end)
def before(s,k,pre):return replace(s,k,pre+k)
def mark(s):
    s=replace(s,'Setup.Validate(command,caps);Profile.configuring=command;','Setup.Validate(command,caps);Profile.configuring=command;Bench.Prepare();')
    s=after(s,'Pilot.Close();Reply();','Bench.Release();')
    s=replace(s,'channel.Close();Pilot.Close();','channel.Close();Pilot.Close();Bench.Release();')
    s=before(s,'        void Update(){','        void FixedUpdate(){if(instance==this)Bench.physics++;}\n')
    s=after(s,'                episodeFrame++;','\n                if(command.op=="auto")Bench.Advanced(episodeFrame,room,Level);')
    s=replace(s,'            var s=Sensors.Read(Level,episodeFrame,room,outcome);\n            mask=Pilot.Plan(s);',
'''            Bench.Begin(episodeFrame,room);
            State s=null;
            if(Bench.read){s=Sensors.Read(Level,episodeFrame,room,outcome);Bench.Sensors(s);}
            int predicted=-1;
            if(Bench.plan){predicted=Pilot.Plan(s);Bench.Plan(s);}
            mask=Bench.Input(episodeFrame,predicted);''')
    return replace(s,'            Pilot.Record(s,mask);','            if(Bench.record)Pilot.Record(s,mask);\n            Bench.Mark(45);Bench.Issued(mask,predicted);')
def measure(s):
    for end,i in [('var player=l.player;',30),('ReadPlayer(s,player);',31),('LiveObjects.Refresh(s.frame,s.room);',32),
                  ('s.enemyCount=foes.Length;',33),('s.projectileCount=shots.Length;',36),
                  ('Field.Read(s,p,foes,objects);',39),('World(s,player,consume);',40),('SceneSurvey.Read(s);',41)]:
        s=after(s,end,'Bench.Mark(%s);'%i)
    for start,i in [('var shots=bullets.Where',34),('Targets.Observe(s,foes);',35),('var objects=props.Where',37),('Castle.Read(s,objects);',38)]:
        s=before(s,start,'Bench.Mark(%s);'%i)
    return s
def make(tag,edits=None):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    build=d/'builds'/slug(tag);ref=d/'stage9b';files=read(e/'基准/controller.json')['files']
    must(not build.exists(),'new build tag required')
    (build/'src').mkdir(parents=True)
    for key,h in files.items():
        p=ref/key
        must(sha(p)==h,'frozen input '+key)
        if key=='Build.ps1':shutil.copyfile(p,build/key)
        if not key.startswith('src/'):continue
        text=p.read_text(encoding='utf-8-sig')
        if p.name=='AgentLink.cs':text=mark(text)
        if p.name=='Readout.cs':text=measure(text)
        if p.name=='Strategy.cs':
            text=after(text,'int key=PlanCore(s);','Bench.Mark(42);')
            text=before(text,'DecisionStudy.Commit(s,key,','Bench.Mark(43);')
            text=after(text,'DecisionStudy.Commit(s,key,lastDodge==t&&s.enemyCount>0&&!s.cleared);','Bench.Mark(44);')
        (build/key).write_text(text,encoding='utf8',newline='\n')
    for f in (here/'probe').glob('*.cs'):shutil.copyfile(f,build/'src'/f.name)
    if edits:edits(build)
    cwd=build
    cmd=['pwsh.exe','-NoLogo','-NoProfile','-NonInteractive','-File',str(build/'Build.ps1'),'-Game',str(d/'content')]
    run=subprocess.run(cmd,cwd=cwd,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    (build/'compile.log').write_bytes(run.stdout+run.stderr)
    if run.returncode:print((run.stdout+run.stderr).decode('utf8',errors='replace')[:1800]);raise RuntimeError('compile')
    manifest=dict(built=stamp(),controller=sha(e/'基准/controller.json'),build=tag,compiler=sha(Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'),
                  overlay=sha(Path(__file__)),sources={p.name:sha(p)for p in sorted((build/'src').glob('*.cs'))},dll=sha(build/'bin/SkulGym.dll'))
    save(build/'manifest.json',manifest);print('PASS',tag,len(manifest['sources']),manifest['dll'])
    return build
if __name__=='__main__':make(sys.argv[1])
