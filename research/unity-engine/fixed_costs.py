"""Static role coverage for measured callback owners, never execute the target assembly."""
from engine_run import *
from collections import Counter,defaultdict
def observe(tag,measurements):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');source=e/'核验'/(slug(measurements)+'.json')
    cells=read(source)['profiles'];top={q['owner']for v in cells.values()for q in v['costs']if q['per_frame_us']>4}
    library=d/'content/Skul_Data/Managed/Assembly-CSharp.dll'
    must(sha(library)==read(e/'基准/installation.json')['files']['Skul_Data/Managed/Assembly-CSharp.dll']['sha'],'version')
    tmp=d/'temp'/slug(tag);tmp.mkdir()
    src=tmp/'FixedCosts.cs';ref=here/'support/FixedCosts.cs.in';shutil.copyfile(ref,src)
    lib=tmp/'Mono.Cecil.dll';shutil.copyfile(d/'content/BepInEx/core/Mono.Cecil.dll',lib)
    exe=tmp/'FixedCosts.exe';csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(csc),'/nologo','/target:exe','/out:'+str(exe),'/r:'+str(lib),str(src)],cwd=tmp,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    raw=subprocess.check_output([str(exe),str(library)],cwd=tmp,creationflags=subprocess.CREATE_NO_WINDOW)
    rows=[v.split('\t')for v in raw.decode('utf-8-sig').splitlines()]
    must(all(len(row)==5 for row in rows),'metadata rows')
    out=defaultdict(Counter);group=Counter();calls=Counter()
    for role,name,m,method,n in rows:
        group[role]+=1
        if name in top:out[name][role]+=1
        if role=='physics':calls[method]+=1
    save(e/'核验'/(tag+'.json'),dict(observed=sha(source),program=sha(library),scanner=sha(ref),method=sha(Path(__file__)),reader=sha(lib),
           calls=rows,categories=group,physics=calls,classes=out,
           limitation='Type level call-site inventory. Never infer per-frame counts, dynamic targets, or safe removal from a static count.'))
    print('ROLES',dict(group));print('PHYSICS',calls.most_common(10))
    for name,v in out.items():print(name,dict(v))
if __name__=='__main__':observe(*sys.argv[1:3])
