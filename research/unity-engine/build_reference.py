"""A separate near-real-time comparator with a bounded, recorded startup phase.
No frames removed. Keep native user inputs and the same nominal 60 Hz cadence.
"""
from build_pacing import *

def reference(build):
    phase(build);src=build/'src'
    def state(s):
        s=after(s,'static bool active;','''
        internal static readonly int Stabilize=Int32.Parse(Environment.GetEnvironmentVariable("LAB_SETTLE_AT")??"0");
        static bool original;
        internal static void ActivateNative(){original=true;}''')
        s=replace(s,'return active&&(test||vanilla);','return active&&(test||(vanilla&&original));')
        return after(s,'internal static void Arm(string folder,int seq){','\n            original=Stabilize==0;')
    rewrite(src/'SimulationClock.cs',state)
    def transition(s):
        s=before(s,'            if(reference&&(','''            if(SimulationClock.Stabilize!=0&&(!reference||SimulationClock.Stabilize<8||SimulationClock.Stabilize>120))
                throw new ArgumentException("real-time entry mode");
''')
        s=replace(s,'if(reference)Time.captureFramerate=0;','if(reference&&SimulationClock.Stabilize==0)Time.captureFramerate=0;')
        s=before(s,'TransitionPace.Step(tick);','''if(reference&&SimulationClock.Stabilize>0&&tick==SimulationClock.Stabilize){
                Time.captureFramerate=0;
                SimulationClock.ActivateNative();
                File.WriteAllText(Path.Combine(root,"release-"+stream.ToString("D3")+".txt"),tick+" "+Time.frameCount+" "+Time.captureFramerate);
            }
            ''')
        return s
    rewrite(src/'BenchCore.cs',transition)
if __name__=='__main__':make(sys.argv[1],reference)
