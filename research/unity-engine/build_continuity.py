"""Factorial experiment on cross-episode monotonic time within the private worker.
Only the already-enumerated simulation clock reads may see the carried offset.
Never adjust Unity's global time, physics, data, collision order, controller or OS.
"""
from build_candidate import *

def continuity(build):
    candidate(build)
    src=build/'src'
    shutil.copyfile(here/'support/ClockEpoch.cs.in',src/'ClockEpoch.cs')
    def managed(s):
        s=after(s,'internal static void Arm(string folder,int seq){','\n            ClockEpoch.Arm(folder,seq,test);')
        s=replace(s,'realtime=Time.realtimeSinceStartup;','realtime=ClockEpoch.ManagedNow();')
        s=after(s,'unscaled=Time.unscaledTime;','\n            ClockEpoch.Begin(realtime,unscaled,frame);')
        s=after(s,'internal static void Finish(){','\n            if(active)ClockEpoch.End();')
        s=replace(s,'if(!active||!test)return Time.realtimeSinceStartup;','if(!active||!test)return ClockEpoch.ManagedNow();')
        s=replace(s,'if(active&&test){tagged.Add','if((active||ClockEpoch.Carrying)&&test){tagged.Add')
        s=replace(s,'if(active&&test&&tagged.TryGetValue','if((active||ClockEpoch.Carrying)&&test&&tagged.TryGetValue')
        return s
    rewrite(src/'SimulationClock.cs',managed)
    def lab(s):
        s=replace(s,'offset=Time.realtimeSinceStartup;SimulationClock.Begin();','offset=ClockEpoch.PolicyNow();ClockEpoch.PolicyEntry(offset);SimulationClock.Begin();')
        s=replace(s,'?Since():Time.realtimeSinceStartup;', '?Since():ClockEpoch.PolicyNow();')
        return s
    rewrite(src/'LabClock.cs',lab)
if __name__=='__main__':make(sys.argv[1],continuity)
