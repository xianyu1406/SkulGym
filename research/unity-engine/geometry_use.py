"""Trace potential readers before testing the presentation-only path in an isolated copy."""
from engine_run import *
def inventory(key):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');sig=read(e/'基准/installation.json')['files']
    lib=d/'content/Skul_Data/Managed';temp=d/'temp'/slug(key);temp.mkdir()
    code=here/'support/GeometryUse.cs.in';source=temp/'GeometryUse.cs';shutil.copyfile(code,source)
    tool=temp/'Mono.Cecil.dll';shutil.copyfile(d/'content/BepInEx/core/Mono.Cecil.dll',tool)
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe';exe=source.with_suffix('.exe')
    subprocess.run([str(csc),'/nologo','/target:exe','/out:'+str(exe),'/r:'+str(tool),str(source)],cwd=temp,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    files=sorted(lib.glob('*.dll'));sigs={k.name:sha(k)for k in files}
    must(all(sigs[k.name]==sig[k.relative_to(d/'content').as_posix()]['sha']for k in files),'library')
    raw=subprocess.check_output([str(exe),*map(str,files)],cwd=temp,creationflags=subprocess.CREATE_NO_WINDOW)
    events=[row.split('\t')for row in raw.decode('utf-8-sig').splitlines()]
    must(all(len(r)==5 and r[1]in sigs for r in events),'format')
    kinds=Counter(r[0]for r in events)
    save(e/'核验'/(slug(key)+'.json'),dict(files=sigs,observer=sha(code),source=sha(Path(__file__)),
       library=sha(tool),calls=events,counts=kinds,scope='Direct metadata and stores only. No inference about indirect access, native readers or the actual cost.'))
    print('CHECKED',len(files),kinds)
    for t in events:
        if t[0]=='store'or t[0]=='mesh'and ('GetMesh'in t[4]or'Assembly-CSharp'in t[1]):print(t)
if __name__=='__main__':inventory(sys.argv[1])
