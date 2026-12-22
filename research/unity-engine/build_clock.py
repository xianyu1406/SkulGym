"""Clock and sampling diagnostics. Opt-in, instrumented copy only."""
from build_index import *
def rewrite(path,f):
    before=path.read_text(encoding='utf8');out=f(before)
    must(before!=out,'no change '+path.name)
    path.write_text(out,encoding='utf8',newline='\n')
def clocks(build):
    index(build)
    p=build/'src'
    rewrite(p/'AgentLink.cs',lambda s:after(s,'ActiveAttacks.Install(patches);','LabClock.Install(patches);'))
    for file,expected in [('Rescues.cs',2),('Strategy.cs',1)]:
        s=(p/file).read_text(encoding='utf8')
        must(s.count('Time.realtimeSinceStartup')==expected,'time sites')
        rewrite(p/file,lambda x:x.replace('Time.realtimeSinceStartup','LabClock.PolicyTime()'))
    def core(s):
        s=after(s,'SceneIndex.Close();','LabClock.End();')
        s=after(s,'SceneIndex.Open(root,stream);','LabClock.Reset(root);')
        s=before(s,'if(tick==0)LoopProbe.Arm();','LabClock.Frame(tick);')
        return replace(s,'if(raw!=null)raw.WriteLine(JsonUtility.ToJson(s));',
          'if(raw!=null){if(!plan && replyFields){s.why=Pilot.Why;Pilot.Report(s);Field.AttachTerrain(s);}raw.WriteLine(JsonUtility.ToJson(s));}')
    rewrite(p/'BenchCore.cs',lambda s:after(core(s),'static readonly bool full=', '') .replace('static readonly bool full=', 'static readonly bool replyFields=Environment.GetEnvironmentVariable("LAB_REPLY")=="1";\n        static readonly bool full='))
if __name__=='__main__':make(sys.argv[1],clocks)
