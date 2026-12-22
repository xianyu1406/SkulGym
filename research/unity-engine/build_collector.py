from build_reference import *
def collection(build):
    reference(build);src=build/'src'
    shutil.copyfile(here/'support/CollectorTrial.cs.in',src/'CollectorTrial.cs')
    def timing(s):
        s=before(s,'MemoryRecorder.Begin(root,stream);','CollectorTrial.Begin(root,stream);')
        return after(s,'MemoryRecorder.Close();','CollectorTrial.Close();')
    rewrite(src/'BenchCore.cs',timing)
if __name__=='__main__':make(sys.argv[1],collection)
