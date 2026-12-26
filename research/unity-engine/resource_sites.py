"""Inspect resource management metadata of the local target without loading it."""
from engine_run import *
from collections import Counter

RULES="""        if(t=="UnityEngine.Resources" && k.StartsWith("Unload"))return "resource_release";
        if(t=="UnityEngine.Resources" && k.StartsWith("Load"))return "resource_load";
        if(t=="UnityEngine.AssetBundle" && k.StartsWith("Unload"))return "bundle_release";
        if(t=="UnityEngine.AssetBundle" && k.StartsWith("Load"))return "bundle_load";
        if(t=="UnityEngine.AudioClip")return "sound_data";
        if(t=="UnityEngine.AudioSource"&& (k=="get_isPlaying"||k.StartsWith("get_time")))return "sound_state";
        if(t=="UnityEngine.Texture2D"&&(k.Contains("Pixel")||k.Contains("RawTexture")||k.Contains("Mip")))return "pixels";
        if(t=="UnityEngine.Texture"||t=="UnityEngine.ImageConversion")return "texture";
        if(t=="UnityEngine.U2D.SpriteAtlas")return "atlas";
        if(t=="UnityEngine.QualitySettings"||t=="UnityEngine.Application"&&k.Contains("LoadingPriority"))return "quality";
        if(t=="UnityEngine.SceneManagement.SceneManager"&&(k.Contains("Load")||k.Contains("Unload")))return "scene";
        if(t=="System.GC"||t=="UnityEngine.Scripting.GarbageCollector")return "collection";
        if(t=="UnityEngine.AsyncOperation"&&k.StartsWith("set_"))return "async_options";
        if(t=="UnityEngine.Object"&&k.Contains("ObjectsOfType"))return "object_group";
        if(t=="UnityEngine.Debug"&&(k.StartsWith("Log")||k.StartsWith("Draw")))return "diagnostic";
"""
def catalog(name):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    lib=d/'content/Skul_Data/Managed/Assembly-CSharp.dll';unity=d/'content/UnityPlayer.dll'
    sig=read(e/'基准/installation.json')['files']
    for path in (lib,unity):must(sha(path)==sig[path.relative_to(d/'content').as_posix()]['sha'],'target mismatch')
    tmp=d/'temp'/slug(name);tmp.mkdir()
    base=here/'ClockInventory.cs';code=base.read_text(encoding='utf8')
    i=code.index('        if(t=="UnityEngine.Time")');j=code.index('        return null;',i)
    src=tmp/'Usage.cs';src.write_text(code[:i]+RULES+code[j:],encoding='utf8')
    exe=src.with_suffix('.exe');support=tmp/'Mono.Cecil.dll';shutil.copyfile(d/'content/BepInEx/core/Mono.Cecil.dll',support)
    csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(csc),'/nologo','/target:exe','/out:'+str(exe),'/r:'+str(support),str(src)],cwd=tmp,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    raw=subprocess.check_output([str(exe),str(lib)],cwd=tmp,creationflags=subprocess.CREATE_NO_WINDOW)
    rows=[v.split('\t')for v in raw.decode('utf-8-sig').splitlines()]
    must(all(len(r)==5 and r[0]==lib.name for r in rows),'metadata')
    data=unity.read_bytes();options={}
    for v in ('memorysetup-main-allocator-block-size','memorysetup-','gc-max-time-slice','job-worker-count','-nographics'):
        options[v]=dict(ascii=data.count(v.encode('ascii')),utf16=data.count(v.encode('utf-16-le')))
    totals=Counter(q[1]for q in rows);calls=Counter(v[-1]for v in rows)
    save(e/'核验'/(slug(name)+'.json'),dict(scanner=sha(Path(__file__)),base=sha(base),target=sha(lib),runtime=sha(unity),
         reader=sha(support),source=sha(src),sites=rows,totals=totals,calls=calls,option_markers=options,
         scope='Metadata references in the managed game assembly only. Marker absence cannot establish unsupported features; a static count is not a runtime frequency.'))
    print('COUNTS',dict(totals));print('MARKERS',options)
    for r in rows:
        if r[1]in ('collection','resource_release','quality','async_options','bundle_release'):print(r[1],r[2],r[3],r[4])
if __name__=='__main__':catalog(sys.argv[1])
