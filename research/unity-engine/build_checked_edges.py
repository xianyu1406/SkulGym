"""Observe key clears apart from held state. Isolate optional unscaled-clock continuity.
The original strategy, physics, cooldown and game callbacks are left intact.
"""
from build_continuity import *
def extend(build):
    continuity(build);src=build/'src'
    def epoch(s):
        s=before(s,'        static bool enabled,prior;',r'''        static readonly bool keepUnscaled=Environment.GetEnvironmentVariable("LAB_UNSCALED_CARRY")=="1";
        static double unscaledOffset;
        static float nativeUnscaled;
        internal static float NowUnscaled(){return (float)((double)Time.unscaledTime+unscaledOffset);}
''')
        s=after(s,'wallBegin=Time.realtimeSinceStartup;', 'nativeUnscaled=Time.unscaledTime;')
        s=after(s,'float real=Time.realtimeSinceStartup;', 'float nativeEnd=Time.unscaledTime;')
        s=before(s,'            using(var f=new StreamWriter(','''            if(prior&&keepUnscaled&&unscaledStart<previousUnscaled)
                throw new InvalidDataException("nonmonotone unscaled clock");
''')
        s=replace(s,r'\tmanagedOffset\tpolicyOffset");',r'\tmanagedOffset\tpolicyOffset\tbaseUnscaledStart\tbaseUnscaledEnd\tunscaledOffset");')
        s=replace(s,'Number(gameOffset),Number(policyOffset)}','Number(gameOffset),Number(policyOffset),Number(nativeUnscaled),Number(nativeEnd),Number(unscaledOffset)}')
        return before(s,'            prior=true;output=null;', '            if(keepUnscaled)unscaledOffset=(double)unscaledEnd-nativeEnd;\n')
    rewrite(src/'ClockEpoch.cs',epoch)
    def timing(s):
        s=replace(s,'unscaled=Time.unscaledTime;', 'unscaled=ClockEpoch.NowUnscaled();')
        return replace(s,'if(!active||!test)return Time.unscaledTime;', 'if(!active||!test)return ClockEpoch.NowUnscaled();')
    rewrite(src/'SimulationClock.cs',timing)
    shutil.copyfile(here/'support/InputCheck.cs.in',src/'InputCheck.cs')
    def observe(s):
        s=after(s,'LabClock.Install(patches);','InputCheck.Install(patches);')
        s=before(s,'            __instance.CommitWithValue(', '            InputCheck.Before(__instance,i);\n')
        return after(s,'1f:0f,updateTick,deltaTime);','\n            InputCheck.After(__instance,i);')
    rewrite(src/'AgentLink.cs',observe)
    def fields(s):
        s=replace(s,'randomD globalDt";','randomD globalDt inputTime inputSeen inputDuplicate inputClear inputBefore inputLast inputEnabled inputRepeat inputDouble clearCalls dialogueCloses";')
        return after(s,'row[10]=Bridge.bindFrame;', 'InputCheck.Observed(row);')
    rewrite(src/'BenchCore.cs',fields)
if __name__=='__main__':make(sys.argv[1],extend)
