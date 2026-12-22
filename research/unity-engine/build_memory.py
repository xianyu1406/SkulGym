from build_pool import *
def memory(build):
    pooled(build)
    p=build/'src/BenchCore.cs'
    def attach(s):
        s=after(s,'LabClock.End();','HeapWatch.Stop();')
        s=after(s,'LabClock.Reset(root);','HeapWatch.Start(root,stream);')
        return after(s,'LabClock.Frame(tick);','HeapWatch.Check(tick,room);')
    rewrite(p,attach)
if __name__=='__main__':make(sys.argv[1],memory)
