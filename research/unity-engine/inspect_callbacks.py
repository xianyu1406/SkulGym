"""Supplement static time-domain audit. Inventory managed presentation dependencies."""
from engine_run import *
from collections import Counter
import csv
def run(label):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    temp=d/'temp'/slug(label);temp.mkdir()
    result=e/'核验'/label;result.mkdir()
    code=here/'ClockInventory.cs'
    a=code.read_text(encoding='utf8')
    start=a.index('        if(t==');end=a.index('        return null;',start)
    a=a[:start]+'''        if(t=="UnityEngine.WaitForEndOfFrame")return "frame_end";
        if(t=="UnityEngine.WaitForFixedUpdate")return "after_physics";
        if(t=="UnityEngine.Canvas"||t=="UnityEngine.CanvasRenderer"||t=="UnityEngine.CanvasGroup")return "canvas";
        if(t=="UnityEngine.Animator"&&k.Contains("Culling"))return "animation_visibility";
        if(k=="get_isVisible"||k=="get_isBatched"||k=="get_isVisibleInHierarchy")return "visibility";
        if(t=="UnityEngine.AudioSource"&&(k=="get_isPlaying"||k.Contains("get_time")))return "audio_progress";
        if(t=="UnityEngine.ParticleSystem"&&(k.Contains("get_is")||k=="IsAlive"||k.Contains("get_time")))return "particle_lifetime";
        if(t=="UnityEngine.Resources"||t=="UnityEngine.AssetBundle"||t=="System.GC")return "lifetime";
        if(t.Contains("UnityEngine.SceneManagement.SceneManager"))return "transition";
        if(k=="get_isActiveAndEnabled")return "active_enabled";
''' +a[end:]
    a=a.replace('foreach(var i in m.Body.Instructions){',r'''switch(m.Name){
            case "OnGUI":case "OnPostRender":case "OnPreRender":case "OnWillRenderObject":
            case "OnBecameVisible":case "OnBecameInvisible":case "OnRenderImage":
            case "OnRenderObject":case "OnCanvasHierarchyChanged":
                Console.WriteLine(label+"\tcallback\t"+t.FullName+"\t"+m.Name+"\t"+m.Name);break;
            }
            foreach(var i in m.Body.Instructions){''')
    src=temp/'Callbacks.cs';src.write_text(a,encoding='utf8')
    dll=d/'content/BepInEx/core/Mono.Cecil.dll'
    shutil.copyfile(dll,temp/dll.name)
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    files=[x for x in sorted((d/'content/Skul_Data/Managed').glob('*.dll')) if not x.name.startswith(('Unity','Microsoft','Mono','System','mscor','netstand'))]+[d/'stage9b/bin/SkulGym.dll']
    program=temp/'Callbacks.exe'
    subprocess.run([str(csc),'/nologo','/target:exe','/out:'+str(program),'/r:'+str(temp/dll.name),str(src)],
                   cwd=temp,timeout=30,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    report=subprocess.run([str(program),*map(str,files)],capture_output=True,cwd=temp,timeout=40,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    rows=[v.split('\t')for v in report.stdout.decode('utf-8-sig').splitlines()]
    with (result/'catalog.csv').open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.writer(f);w.writerow(['assembly','scope','source','method','api']);w.writerows(rows)
    total=Counter(row[1] for row in rows)
    save(result/'report.json',dict(entries=total,at=stamp(),source=sha(Path(__file__)),instrument=sha(src),catalog=sha(result/'catalog.csv'),assemblies={v.name:sha(v)for v in files}))
    print(total)
    for group in ['callback','frame_end','audio_progress','particle_lifetime']:
        print(group,[(row[2],row[3])for row in rows if row[1]==group][:10])
if __name__=='__main__':run(sys.argv[1])
