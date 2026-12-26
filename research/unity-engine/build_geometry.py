"""Diagnostic and candidate for exact non-mask, unmodified image draws on the Null device."""
from build_engine_only import *
from build_probe import after,before
def inject_geometry(folder):
    def link(s):return after(s,'InputCheck.Install(patches);','GeometryTrial.Install(patches);')
    def loop(s):
        s=before(s,'LoopProbe.End();','GeometryTrial.End();')
        s=after(s,'LoopProbe.Start(root,stream);','GeometryTrial.Open(root,stream);')
        s=before(s,'if(tick!=frames || valid)','GeometryTrial.Begin(tick);')
        return after(s,'CallbackWatch.Finish();','GeometryTrial.Finish(t);')
    rewrite(folder/'src/AgentLink.cs',link);rewrite(folder/'src/BenchCore.cs',loop)
    shutil.copyfile(here/'support/GeometryTrial.cs.in',folder/'src/GeometryTrial.cs')
def compile_study(name,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');file=e/'核验'/(slug(inventory)+'.json')
    meta=read(file);lib=d/'content/Skul_Data/Managed'
    must(all(sha(lib/n)==h for n,h in meta['files'].items())and meta['observer']==sha(here/'support/GeometryUse.cs.in'),'metadata match')
    must(not any(k=='mesh'and f=='UnityEngine.CanvasRenderer.GetMesh'for k,_,_,_,f in meta['calls']),'direct consumers')
    build(name,inject_geometry,('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','GeometryTrial.cs'),
        dict(script=sha(Path(__file__)),source=sha(here/'support/GeometryTrial.cs.in'),metadata=sha(file)))
if __name__=='__main__':compile_study(*sys.argv[1:3])
