"""A scoped engineering experiment on unscaled time, not part of a scoring controller."""
from build_memory import *
def managed(build):
    memory(build)
    src=build/'src';sites=read(here/'simulation_sites.json')
    methods=sorted({tuple(v[:3])for v in sites});instructions=sum(v[4]for v in sites)
    must(instructions==83 and len(methods)==65,'review managed coverage')
    code=(here/'support/SimulationClock.cs.in').read_text(encoding='utf8')
    text='\n'.join('            Resolve(selected,'+','.join(json.dumps(v) for v in m)+');'for m in methods)
    code=code.replace('__METHODS__',text).replace('__COUNT__',str(instructions))
    (src/'SimulationClock.cs').write_text(code,encoding='utf8',newline='\n')
    def link(s):
        s=after(s,'ActiveAttacks.Install(patches);','SimulationClock.Install(patches);')
        return after(s,'static bool GameDelta(ChronometerBase __instance,ref float __result){','\n            if(SimulationClock.OriginalChronometer)return true;')
    rewrite(src/'AgentLink.cs',link)
    def lab(s):
        s=replace(s,'active!=0&&policy!="wall"','active!=0&&policy!="wall"&&policy!="native"')
        s=replace(s,'if(policy!="wall"&&policy!="agent"&&policy!="interaction")',
          'if(policy!="wall"&&policy!="agent"&&policy!="interaction"&&policy!="simulation"&&policy!="native")')
        s=after(s,'offset=Time.realtimeSinceStartup;','SimulationClock.Begin();')
        s=after(s,'static void Reset(string root){','SimulationClock.Arm(root,generation);')
        s=after(s,'static void End(){','SimulationClock.Finish();')
        return s
    rewrite(src/'LabClock.cs',lab)
    def bench(s):
        s=replace(s,'randomA randomB randomC randomD";','randomA randomB randomC randomD globalDt";')
        return after(s,'row[73]=Time.realtimeSinceStartup;', 'row[80]=Chronometer.global.deltaTime;')
    rewrite(src/'BenchCore.cs',bench)
if __name__=='__main__':make(sys.argv[1],managed)
