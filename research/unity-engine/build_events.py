from build_presentation import *
def events(build):
    display(build)
    src=build/'src'
    shutil.copyfile(here/'support/EventWatch.cs.in',src/'EventWatch.cs')
    rewrite(src/'AgentLink.cs',lambda s:before(s,'ContactLog.Install(patches);','EventWatch.Install(patches);'))
    rewrite(src/'ContactLog.cs',lambda s:before(s,'            if(__instance.owner==null)return;','            EventWatch.Hit(__instance,__0,__1,__result);\n'))
    def change(s):
        s=after(s,'HeapWatch.Stop();','EventWatch.Close();')
        s=after(s,'HeapWatch.Start(root,stream);','EventWatch.Open(root,stream);')
        return after(s,'LabClock.Frame(tick);','EventWatch.Frame(tick);')
    rewrite(src/'BenchCore.cs',change)
if __name__=='__main__':make(sys.argv[1],events)
