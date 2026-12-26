"""Rebuild the selected private configuration with one narrow hold-clock observation.
Never edit an existing build, game, policy, thresholds, or controls.
"""
from engine_run import *
from build_probe import make,replace,before,after
from journal_trial import inject as baseline
from build_cadence import rewrite

def amend(s):
    a='IEnumerable<CodeInstruction> Select(IEnumerable<CodeInstruction> input)'
    s=replace(s,a,a[:-1]+', MethodBase original)')
    s=before(s,'            foreach(var ins in input){\n                var ctor=',r'''            bool singleHold=original.DeclaringType==typeof(InControl.OneAxisInputControl) && original.Name=="Commit";
''')
    s=replace(s,'if(Source(ins,"realtimeSinceStartup")){ins.operand=Local("Real");sites++;}',
                'if(Source(ins,"realtimeSinceStartup")){ins.operand=Local(singleHold?"RepeatRead":"Real");sites++;}')
    s=before(s,'        static float Real(){',r'''        static float RepeatRead(){
            if(!active||!test||!RepeatObserver.Inside)return Real();
            realCalls++;
            float start=RepeatObserver.Origin(realtime);
            return RepeatObserver.Read(start+(Time.frameCount-frame)/60f);
        }
''')
    return before(s,'            ClockEpoch.Begin(realtime,unscaled,frame);','            RepeatObserver.Begin();\n')

def instrument(src,record):
    baseline(src,record)
    f=src/'src'
    shutil.copyfile(here/'support/RepeatObserver.cs.in',f/'RepeatObserver.cs')
    rewrite(f/'SimulationClock.cs',amend)
    def observe(s):
        s=after(s,'static void Install(Harmony h){','\n            RepeatObserver.Install();')
        return after(s,'static void Observed(double[] row){','\n            RepeatObserver.Observe(row,observed,current);')
    rewrite(f/'InputCheck.cs',observe)
    def scoped(s):
        marker='            __instance.CommitWithValue('
        start=s.index(marker);end=s.index('\n',start)
        original=s[start:end]
        return replace(s,original,'            RepeatObserver.Enter(i);\n            try {\n    '+original+'\n            } finally {RepeatObserver.Exit();}')
    rewrite(f/'AgentLink.cs',scoped)
    names='repeatRead repeatDuplicate repeatMixed repeatTime '+' '.join(prefix+str(i)for prefix in ('deadline','initialDelay','nextDelay')for i in range(18))+' repeatReadFrame repeatWriteFrame'
    rewrite(f/'BenchCore.cs',lambda s:replace(s,'skullKey secondKey";','skullKey secondKey '+names+'";'))
def build(tag,base,inventory):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    p=d/'builds'/slug(base);f=e/'核验'/(slug(inventory)+'.json')
    x=read(p/'calls.json');m=read(p/'manifest.json')
    must(x['source']==sha(f) and x['library']==m['dll']==sha(p/'bin/SkulGym.dll')==read(e/'核验/rebuild14.json')['comparison']['second'],'verified program')
    must(read(f)['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'game')
    q=make(tag,lambda a:instrument(a,read(f)))
    n=read(q/'manifest.json')
    delta=sorted(k for k,v in n['sources'].items()if m['sources'].get(k)!=v)
    must(set(m['sources'])<=set(n['sources'])and delta==['AgentLink.cs','BenchCore.cs','InputCheck.cs','RepeatObserver.cs','SimulationClock.cs'],'unrelated source')
    save(q/'scope.json',dict(script=sha(Path(__file__)),input=sha(d/'content/Skul_Data/Managed/InControl.dll'),
       source=sha(here/'support/RepeatObserver.cs.in'),files=delta,reference=m['dll'],manifest=sha(q/'manifest.json'),library=n['dll'],
       mode='Cold full-input replay only. Observed PlayerAction commits only. No substitution of response bits.'))
    print('SCOPE',delta)
if __name__=='__main__':build(*sys.argv[1:4])
