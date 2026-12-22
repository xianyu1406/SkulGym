from build_events import *

def callbacks(build):
    events(build)
    src=build/'src'
    shutil.copyfile(here/'support/CallbackWatch.cs.in',src/'CallbackWatch.cs')
    rewrite(src/'AgentLink.cs',lambda s:after(s,'Bench.Begin(episodeFrame,room);','CallbackWatch.Begin(instance,episodeFrame);'))
    def attach(s):
        s=after(s,'EventWatch.Close();','CallbackWatch.Close();')
        s=after(s,'EventWatch.Open(root,stream);','CallbackWatch.Prepare(root,stream);')
        return after(s,'internal static void Advanced(int t,int room,LevelManager level){','CallbackWatch.Finish();')
    rewrite(src/'BenchCore.cs',attach)
if __name__=='__main__':make(sys.argv[1],callbacks)
