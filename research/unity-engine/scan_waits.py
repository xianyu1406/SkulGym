"""Inventory original managed wait observations without loading any game code."""
from engine_run import *
from collections import Counter
def read_calls(name):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    library=d/'content/Skul_Data/Managed/Assembly-CSharp.dll'
    must(sha(library)==read(e/'基准/installation.json')['files']['Skul_Data/Managed/Assembly-CSharp.dll']['sha'],'game version')
    tmp=d/'temp'/slug(name);tmp.mkdir()
    p=here/'ClockInventory.cs';code=p.read_text(encoding='utf8')
    cut=code.index('        if(t=="UnityEngine.Time")');end=code.index('        return null;',cut)
    code=code[:cut]+'''        if(t.StartsWith("GameResources.Request"+((char)96)+"1<")&&k=="get_isDone"
             &&call.Parameters.Count==0&&call.ReturnType.FullName=="System.Boolean")return "ready";
        if(t.StartsWith("GameResources.")&&k=="LoadAsync")return "start";
'''+code[end:]
    source=tmp/'WaitRanges.cs';source.write_text(code,encoding='utf-8')
    exe=source.with_suffix('.exe');lib=tmp/'Mono.Cecil.dll'
    shutil.copyfile(d/'content/BepInEx/core/Mono.Cecil.dll',lib)
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(compiler),'/nologo','/target:exe','/out:'+str(exe),'/r:'+str(lib),str(source)],cwd=tmp,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    raw=subprocess.check_output([str(exe),str(library)],cwd=tmp,creationflags=subprocess.CREATE_NO_WINDOW)
    rows=[s.split('\t')for s in raw.decode('utf-8-sig').splitlines()]
    must(all(len(row)==5 for row in rows),'wait site columns')
    calls=Counter((v[2].replace('/','+'),v[3])for v in rows if v[1]=='ready')
    selected=[dict(owner=t,method=f,count=n)for (t,f),n in sorted(calls.items())if f=='MoveNext']
    save(e/'核验'/(slug(name)+'.json'),dict(observed=rows,selected=selected,support=sha(lib),scanner=sha(Path(__file__)),template=sha(p),program=sha(library),
          scope='Count managed reads of a Boolean completion flag. A read alone does not demonstrate a blocked wait or a gameplay effect.'))
    print('PASS managed',sum(calls.values()),'reads in',len(calls),'methods, coroutine sites',len(selected),'statements',sum(r['count']for r in selected))
    for (t,f),n in sorted(calls.items()):print(n,t,f)
if __name__=='__main__':read_calls(sys.argv[1])
