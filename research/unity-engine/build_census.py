"""Instrument sampling only in the engine-only development copy."""
from build_engine_only import *
from build_probe import before,after
def inject_census(folder):
    def setup(s):
        s=before(s,'LoopProbe.End();','ScriptCensus.End();')
        s=after(s,'LoopProbe.Start(root,stream);','ScriptCensus.Start(root,stream);')
        return after(s,'HeapWatch.Check(tick,room);','ScriptCensus.Observe(tick,room);')
    rewrite(folder/'src/BenchCore.cs',setup)
    shutil.copyfile(here/'support/ScriptCensus.cs.in',folder/'src/ScriptCensus.cs')
if __name__=='__main__':
    build(sys.argv[1],inject_census,('BenchCore.cs','ClockEpoch.cs','ScriptCensus.cs'),
           dict(script=sha(Path(__file__)),source=sha(here/'support/ScriptCensus.cs.in')))
