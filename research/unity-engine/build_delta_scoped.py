"""Control for the global getter in the fixed-capture reference.
Outside an explicitly recorded diagnostic the build cannot run.
"""
from engine_run import *
from build_delta_observer import overlay,make
from build_clock import rewrite
from build_probe import replace
def generate(name,registry):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    f=e/'核验'/(slug(registry)+'.json');r=read(f)
    must(sha(d/'content/Skul_Data/Managed/Assembly-CSharp.dll')==r['program'],'version')
    def add(build):
        overlay(build,r)
        # Keep the identical existing 60-Hz control path of the legacy bridge.
        # This suppresses the extra switch only in the instrumented diagnostic.
        rewrite(build/'src/AgentLink.cs',lambda s:replace(s,'if(SimulationClock.OriginalChronometer)return true;',
            'if(SimulationClock.OriginalChronometer&&Time.captureFramerate!=60)return true;'))
    b=make(slug(name),add)
    save(b/'calls.json',dict(library=sha(b/'bin/SkulGym.dll'),source=sha(f),sequence=r['selected'],generator=sha(Path(__file__)),
        base=sha(here/'build_delta_observer.py'),changes='Retain the legacy fixed capture global getter for both constant and recorded managed deltas.'))
if __name__=='__main__':generate(*sys.argv[1:3])
