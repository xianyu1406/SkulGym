"""Instrument an independent source copy for blank-save control attribution only."""
from engine_run import *
from build_probe import after,before
def observer(source):
    source=after(source,'ActiveAttacks.Reset();Pilot.Reset();WinOrigin="";Rescues.Start();','NativeInputLog.Open();')
    source=after(source,'            Pilot.Record(s,mask);','\n            NativeInputLog.Before(episodeFrame,mask,Level.player!=null,s);')
    source=after(source,'                episodeFrame++;','\n                if(command.op=="auto")NativeInputLog.After(episodeFrame,Level.player!=null);')
    source=before(source,'Pilot.Close();Reply();','NativeInputLog.Close();')
    return after(source,'void OnApplicationQuit(){','NativeInputLog.Close();')
def make_log(tag):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');base=d/'stage9b'
    b=d/'builds'/slug(tag);c=e/'基准/controller.json';spec=read(c)
    code=observer((base/'src/AgentLink.cs').read_text(encoding='utf-8-sig'))
    must(not b.exists(),'existing version')
    src=b/'src';src.mkdir(parents=True)
    for k,v in spec['files'].items():
        p=base/k;must(sha(p)==v,'original changed')
        if k=='src/AgentLink.cs':(b/k).write_text(code,encoding='utf8',newline='\n')
        elif k=='Build.ps1'or k.startswith('src/'):shutil.copyfile(p,b/k)
    shutil.copyfile(here/'support/NativeInputLog.cs.in',src/'NativeInputLog.cs')
    build=subprocess.run(['pwsh.exe','-NoLogo','-NoProfile','-NonInteractive','-File',str(b/'Build.ps1'),'-Game',str(d/'content')],
            cwd=b,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
    (b/'compile.log').write_bytes(build.stdout+build.stderr)
    must(build.returncode==0,'inspect build log')
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    output=dict(built=stamp(),controller=sha(c),build=tag,compiler=sha(compiler),overlay=sha(Path(__file__)),
       sources={f.name:sha(f) for f in sorted(src.glob('*.cs'))},dll=sha(b/'bin/SkulGym.dll'))
    save(b/'manifest.json',output);print('VERIFIED BUILD',tag,len(output['sources']),output['dll'])
if __name__=='__main__':make_log(sys.argv[1])
