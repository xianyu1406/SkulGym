from build_typed import *

def launch(build):
    active(build)
    src=build/'src';shutil.copyfile(here/'support/LaunchTrace.cs.in',src/'LaunchTrace.cs')
    def add(s):
        s=before(s,'patches=new Harmony("local.skulgym.bridge");','LaunchTrace.Init();')
        s=after(s,'channel=new Channel(port);','LaunchTrace.Listen();')
        s=after(s,'            isolated=true;','LaunchTrace.Profile();')
        s=before(s,'            boot=true;','            LaunchTrace.Complete();\n')
        return after(s,'        void Update(){','\n            LaunchTrace.Sample();')
    rewrite(src/'AgentLink.cs',add)
if __name__=='__main__':make(sys.argv[1],launch)
