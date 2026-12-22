from build_phase_probe import *

def align(build):
    clocks(build)
    src=build/'src';shutil.copyfile(here/'support/TitleAlignment.cs.in',src/'TitleAlignment.cs')
    def actor(s):
        s=after(s,'            caps=Setup.Limits();','TitleAlignment.Begin();')
        s=replace(s,'ready=boot, isolated=isolated','ready=boot&&TitleAlignment.Ready, isolated=isolated')
        s=after(s,'            LaunchTrace.Sample();','TitleAlignment.Observe();')
        s=before(s,'            Bench.Begin(episodeFrame,room);','            TitleAlignment.StartWorld(episodeFrame);\n')
        return s
    rewrite(src/'AgentLink.cs',actor)
if __name__=='__main__':make(sys.argv[1],align)
