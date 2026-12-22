"""Optional phase-aware pacing. Observation mode does not wait."""
from build_window import *
def phase(build):
    window(build);src=build/'src'
    shutil.copyfile(here/'support/TransitionPace.cs.in',src/'TransitionPace.cs')
    def markers(s):
        return after(s,'static int pendingLoads;','''
        internal static int PendingLoads { get { return pendingLoads; } }
        internal static bool MapPending {
            get {
                var current=Level;
                return current==null||current.currentChapter==null||current.currentChapter.map==null;
            }
        }
''')
    rewrite(src/'AgentLink.cs',markers)
    def timing(s):
        s=after(s,'LabClock.Reset(root);','TransitionPace.Prepare(root,stream);')
        s=before(s,'LabClock.Frame(tick);','TransitionPace.Step(tick);')
        return after(s,'LabClock.End();','TransitionPace.Close();')
    rewrite(src/'BenchCore.cs',timing)
if __name__=='__main__':make(sys.argv[1],phase)
