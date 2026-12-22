from build_launch import *

def counters(build):
    launch(build)
    src=build/'src'
    shutil.copyfile(here/'support/MemoryRecorder.cs.in',src/'MemoryRecorder.cs')
    def add(s):
        s=after(s,'HeapWatch.Start(root,stream);','MemoryRecorder.Begin(root,stream);')
        s=after(s,'HeapWatch.Check(tick,room);','MemoryRecorder.Tick(tick,room);')
        return after(s,'HeapWatch.Stop();','MemoryRecorder.Close();')
    rewrite(src/'BenchCore.cs',add)
if __name__=='__main__':make(sys.argv[1],counters)
