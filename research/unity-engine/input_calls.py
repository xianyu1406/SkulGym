"""Read-only call-site count for local managed input resets, double and repeat reads."""
from engine_run import *
def inventory(label):
    x=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    temp=x/'temp'/slug(label);temp.mkdir()
    src=here/'ClockInventory.cs'
    code=src.read_text(encoding='utf8')
    start=code.index('        if(t=="UnityEngine.Time")')
    end=code.index('        return null;',start)
    code=code[:start]+'''        if(t.StartsWith("InControl.")&&
           (k=="ClearInputState"||k=="get_IsDoublePressed"||k=="get_WasRepeated"||
            k=="get_WasPressed"||k=="get_WasReleased"||k=="get_unscaledTime"))return "input";
        if(t=="UnityEngine.Time"&&(k=="get_realtimeSinceStartup"||k=="get_unscaledTime"))return "timer";
'''+code[end:]
    original=x/'content/BepInEx/core/Mono.Cecil.dll';lib=temp/original.name;shutil.copyfile(original,lib)
    c=temp/'InputCalls.cs';c.write_text(code,encoding='utf8',newline='\n');exe=c.with_suffix('.exe')
    managed=x/'content/Skul_Data/Managed'
    files=[p for p in sorted(managed.glob('*.dll')) if not p.name.startswith(('Unity','System','Mono','Microsoft','mscor','netstand'))]
    tool=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(tool),'/nologo','/target:exe','/out:'+str(exe),'/r:'+str(lib),str(c)],cwd=temp,creationflags=subprocess.CREATE_NO_WINDOW,check=True)
    out=subprocess.check_output([str(exe),*map(str,files)],cwd=temp,creationflags=subprocess.CREATE_NO_WINDOW)
    rows=[r.split('\t')for r in out.decode('utf8').splitlines()]
    chosen=[r for r in rows if r[1]=='input'or r[0]=='InControl.dll']
    must(all(len(r)==5 for r in chosen),'schema')
    for v in chosen:
        if v[1]=='input'and not v[-1].endswith(('get_WasPressed','get_WasReleased')):print(' '.join(v))
    save(e/'核验'/(slug(label)+'.json'),dict(sites=chosen,assemblies={p.name:sha(p)for p in files},source=sha(Path(__file__)),template=sha(src),
        note='Observed static call sites only. A binding clear request is not proof of a suppressed key edge.'))
    print('PASS',len(chosen))
if __name__=='__main__':inventory(sys.argv[1])
