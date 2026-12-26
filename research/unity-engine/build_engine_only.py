"""Permit a single measured cold-engine epoch with no policy sessions, in the private rig only."""
from engine_run import *
from build_probe import make,replace
from build_cadence import rewrite
from journal_trial import inject
def clock_only(s):
    key='if(!simulation||!Application.isBatchMode||Environment.GetEnvironmentVariable("LAB_WARM")!="1"||'
    return replace(s,key,'''bool raw=Environment.GetEnvironmentVariable("LAB_MODE")=="engine";
            bool oneCold=raw && seq==0 && !enabled && !prior && !NativeSlot.Enabled &&
               Environment.GetEnvironmentVariable("LAB_WARM")==null &&
               !String.IsNullOrEmpty(Environment.GetEnvironmentVariable("LAB_TAPE")) &&
               Environment.GetEnvironmentVariable("PILOT_DECISION_LOG")=="no" &&
               Environment.GetEnvironmentVariable("LAB_CALLBACKS")=="1" && mode=="both" && keepUnscaled;
            if(!simulation||!Application.isBatchMode||(raw?!oneCold:Environment.GetEnvironmentVariable("LAB_WARM")!="1")||''')
def base(folder):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    f=e/'核验/waitsites25.json';v=read(f);ref=d/'builds/financial14';previous=read(ref/'calls.json')
    must(previous['source']==sha(f) and v['program']==sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll'),'source')
    inject(folder,v)
    frozen=read(ref/'manifest.json')['sources']
    must({k.name:sha(k)for k in(folder/'src').glob('*.cs')}==frozen,'unmodified prior build')
    rewrite(folder/'src/ClockEpoch.cs',clock_only)
def build(name,apply=None,expected=('ClockEpoch.cs',),origin=None):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');ref=d/'builds/financial14'
    v=read(ref/'manifest.json');must(v['dll']==read(e/'核验/rebuild14.json')['comparison']['second'],'frozen binary')
    def setup(folder):
        base(folder)
        if apply:apply(folder)
    root=make(slug(name),setup);new=read(root/'manifest.json')
    changed=sorted(k for k,h in new['sources'].items()if v['sources'].get(k)!=h)
    must(changed==sorted(expected)and set(v['sources'])<=set(new['sources']),'undeclared delta')
    save(root/'engine-only.json',dict(program=new['dll'],reference=v['dll'],source=sha(Path(__file__)),diff=changed,
       extension=origin,game=sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll')))
    return root
if __name__=='__main__':build(sys.argv[1])
