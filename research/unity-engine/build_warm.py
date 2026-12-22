"""Preserve evidence from every engineering episode in its own immutable directory.

The original gameplay reset still runs. No additional state wipe, synthetic
reward, re-seeding or change to the agent is made. A mismatched reset is data.
"""
from build_counters import *
def isolated_logs(build):
    counters(build)
    src=build/'src'
    def activate(s):
        s=replace(s,'static readonly string folder=Environment.GetEnvironmentVariable("PILOT_LOG");','''static readonly string parentLog=Environment.GetEnvironmentVariable("PILOT_LOG");
        static string folder=parentLog;
        static int generationLog;
        static void NewLog(){
            if(Environment.GetEnvironmentVariable("LAB_WARM")!="1")return;
            if(NativeSlot.Enabled||!Application.isBatchMode||String.IsNullOrEmpty(parentLog))throw new InvalidOperationException("isolation");
            string path=Path.Combine(parentLog,"sample-"+(generationLog++).ToString("D3"));
            if(Directory.Exists(path)||File.Exists(path))throw new IOException("used log");
            Directory.CreateDirectory(path);folder=path;
        }''')
        return replace(s,'Components.Clear();Close();DecisionStudy.Start(folder);','Components.Clear();Close();NewLog();DecisionStudy.Start(folder);')
    rewrite(src/'Pilot.cs',activate)
if __name__=='__main__':make(sys.argv[1],isolated_logs)
