"""Bounded directional input readback. Deploy only into a newly generated experiment."""
from engine_run import *
from build_probe import replace,after,before,make
from build_cadence import rewrite
from journal_trial import inject

def hooks(s):
    a='IEnumerable<CodeInstruction> Select(IEnumerable<CodeInstruction> input)'
    s=replace(s,a,a[:-1]+', MethodBase original)')
    s=before(s,'            foreach(var ins in input){\n                var ctor=',r'''            bool inputUpdate=original.DeclaringType==typeof(InControl.PlayerAction) && original.Name=="Update";
''')
    s=replace(s,'if(Source(ins,"unscaledTime")){ins.operand=Local("Unscaled");sites++;}',
                'if(Source(ins,"unscaledTime")){ins.operand=Local(inputUpdate?"ButtonClock":"Unscaled");sites++;}')
    s=before(s,'        static float Unscaled(){',r'''        static float ButtonClock(){
            if(!active||!test||!DirectionObserver.Borrow)return Unscaled();
            timeCalls++;
            return DirectionObserver.Origin+(Time.frameCount-frame)/60f;
        }
''')
    s=after(s,'            ClockEpoch.Arm(folder,seq,test);','DirectionObserver.Open(folder,seq);')
    s=after(s,'            ClockEpoch.Begin(realtime,unscaled,frame);','DirectionObserver.Start();')
    s=before(s,'            if(active)ClockEpoch.End();','            DirectionObserver.Finish();\n')
    return after(s,'        internal static void Install(Harmony h){','\n            DirectionObserver.Install(h);')
def make_source(dest,reg):
    inject(dest,reg)
    f=dest/'src'
    shutil.copyfile(here/'support/DirectionObserver.cs.in',f/'DirectionObserver.cs')
    rewrite(f/'SimulationClock.cs',hooks)
    def agent(s):
        s=after(s,'static void After(PlayerAction value,int i){','\n            DirectionObserver.Commit(i);')
        return after(s,'static void Observed(double[] row){','\n            DirectionObserver.Stamps(row,observed);')
    rewrite(f/'InputCheck.cs',agent)
    names=' '.join('pressedAt'+str(i)for i in range(18))
    rewrite(f/'BenchCore.cs',lambda s:replace(s,'skullKey secondKey";','skullKey secondKey '+names+'";'))
def build(name,original,inventory,discovery):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    a=d/'builds'/slug(original);m=read(a/'manifest.json')
    sites=e/'核验'/(slug(inventory)+'.json');source=e/'核验'/(slug(discovery)+'.json')
    must(read(a/'calls.json')['source']==sha(sites)and sha(a/'bin/SkulGym.dll')==m['dll']==read(e/'核验/rebuild14.json')['comparison']['second'],'selected source')
    hashes=read(source)['views']['managed']['hashes']
    must(all(sha(d/'content/Skul_Data/Managed'/s)==hashes[s]for s in ('InControl.dll','Assembly-CSharp.dll')),'same methods')
    out=make(name,lambda p:make_source(p,read(sites)))
    z=read(out/'manifest.json')
    delta=sorted(k for k,v in z['sources'].items()if m['sources'].get(k)!=v)
    must(set(m['sources'])<=set(z['sources'])and delta==['BenchCore.cs','DirectionObserver.cs','InputCheck.cs','SimulationClock.cs'],'isolated scope')
    save(out/'scope.json',dict(script=sha(Path(__file__)),file=sha(here/'support/DirectionObserver.cs.in'),program=z['dll'],
         base=m['dll'],inventory=sha(source),change=delta))
if __name__=='__main__':build(*sys.argv[1:5])
