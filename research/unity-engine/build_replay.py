"""A controlled, script-only test of the timing dependency of native physics."""
from build_reference import *
def timing(build):
    reference(build)
    src=build/'src'
    shutil.copyfile(here/'support/TimeTape.cs.in',src/'TimeTape.cs')
    def bench(s):
        s=after(s,'LabClock.Reset(root);','TimeTape.Start(root,stream);')
        s=after(s,'LabClock.End();','TimeTape.End();')
        return before(s,'TransitionPace.Step(tick);','TimeTape.Apply(tick);')
    rewrite(src/'BenchCore.cs',bench)
    def game(s):
        must(s.count('(Time.frameCount-frame)/60f')==2,'two timing reads')
        s=s.replace('(Time.frameCount-frame)/60f','TimeTape.GameSeconds(Time.frameCount-frame)')
        return replace(s,'dtCalls++;return 1f/60f;','dtCalls++;return TimeTape.NativeStep();')
    rewrite(src/'SimulationClock.cs',game)
    rewrite(src/'LabClock.cs',lambda s:replace(s,'offset+(Time.frameCount-anchor)/60f','offset+TimeTape.GameSeconds(Time.frameCount-anchor)'))
if __name__=='__main__':make(sys.argv[1],timing)
