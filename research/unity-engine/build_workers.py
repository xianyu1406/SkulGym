from build_collector import *
def queue(build):
    collection(build);src=build/'src'
    shutil.copyfile(here/'support/Workers.cs.in',src/'Workers.cs')
    def update(s):
        s=after(s,'stream++;','Workers.Arm(root,stream);')
        s=before(s,'TransitionPace.Step(tick);','Workers.Verify(tick);')
        return after(s,'CollectorTrial.Close();','Workers.End();')
    rewrite(src/'BenchCore.cs',update)
if __name__=='__main__':make(sys.argv[1],queue)
