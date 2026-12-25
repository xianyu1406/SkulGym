"""Preserve all game clocks except the selected managed unscaled-delta exposure."""
from build_wait_probe import make_poll
from build_probe import make,after,before,replace,shutil,here,envroot,slug,read,sha,must,save,Path,sys
from build_clock import rewrite
def overlay(build,sites):
    make_poll(build,sites)
    src=build/'src'
    shutil.copyfile(here/'support/DeltaObservation.cs.in',src/'DeltaObservation.cs')
    def meter(s):
        s=after(s,'TransitionPace.Prepare(root,stream);','DeltaObservation.Open(root,stream);')
        s=after(s,'TransitionPace.Close();','DeltaObservation.End();')
        return before(s,'TransitionPace.Step(tick);','DeltaObservation.Set(tick);')
    rewrite(src/'BenchCore.cs',meter)
    rewrite(src/'SimulationClock.cs',lambda s:replace(s,'dtCalls++;return 1f/60f;','dtCalls++;return DeltaObservation.Next();'))
def generate(name,sites):
    lab=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    f=e/'核验'/(slug(sites)+'.json');v=read(f)
    must(v['program']==sha(lab/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'site coverage')
    build=make(slug(name),lambda p:overlay(p,v))
    save(build/'calls.json',dict(library=sha(build/'bin/SkulGym.dll'),source=sha(f),sequence=v['selected'],
        build=sha(Path(__file__)),template=sha(here/'support/DeltaObservation.cs.in')))
if __name__=='__main__':generate(*sys.argv[1:3])
