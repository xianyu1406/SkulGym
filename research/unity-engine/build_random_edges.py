"""Probe the order of interval-level disagreement without intervening on draws."""
from build_geometry import *
def observe(folder):
    inject_geometry(folder)
    src=folder/'src'
    def hooks(s):
        s=after(s,'GeometryTrial.Open(root,stream);','RandomEdges.Open(root,stream);')
        s=before(s,'GeometryTrial.End();','RandomEdges.Close();')
        s=before(s,'GeometryTrial.Finish(t);','RandomEdges.Finish(t);')
        return after(s,'GeometryTrial.Begin(tick);','RandomEdges.Begin(tick);')
    rewrite(src/'BenchCore.cs',hooks)
    rewrite(src/'LoopProbe.cs',lambda s:after(s,'static void Split(int next){','RandomEdges.Edge(next);'))
    shutil.copyfile(here/'support/RandomEdges.cs.in',src/'RandomEdges.cs')
def assemble(name):
    e=envroot('SKUL_EVIDENCE');src=e/'核验/ui_noagent24a26_edges.json'
    must(read(src)['method']==sha(here/'first_split.py'),'frozen previous atlas')
    root=build(name,observe,('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','GeometryTrial.cs','LoopProbe.cs','RandomEdges.cs'),
           dict(source=sha(here/'support/RandomEdges.cs.in'),code=sha(Path(__file__)),atlas=sha(src)))
    prev=read(envroot('SKUL_LAB')/'builds/drawless26/manifest.json')['sources']
    now=read(root/'manifest.json')['sources']
    must(sorted(k for k,v in now.items()if prev.get(k)!=v)==['BenchCore.cs','LoopProbe.cs','RandomEdges.cs'],'observer-only delta')
if __name__=='__main__':assemble(sys.argv[1])
