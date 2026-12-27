"""Package tracked motion sources at explicit commits, without game files or weights."""
from pathlib import Path
import argparse,hashlib,json,os,subprocess,sys,zipfile

MOTION="e668ad42b5b35a06d70126540ef51874a66eff9e"
COST="00479c19f63262705370cf1bbe08b4985a7763bc"
EVIDENCE="65b90d8ac72276e2e88acfec252cffc3a09a1612"
def data(repo,rev,path):
    return subprocess.check_output(['git','-C',str(repo),'show',rev+':'+path],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
def archive(repo,dest):
    inputs={};sources={}
    def member(dst,raw,source):
        if dst in inputs or len(raw)>260000 or ('..'in Path(dst).parts):raise ValueError(dst)
        inputs[dst]=raw
        sources[dst]=dict(source,sha256=hashlib.sha256(raw).hexdigest())
    def add(rev,base,path,directory):
        raw=data(repo,rev,base+path)
        member(directory+path,raw,dict(commit=rev,path=base+path))
    for rev,names,tests in [
       (MOTION,'MotionFeedback MotionWorld ContactPlanner ReachEvidence ImpulseFeedback','MotorReplay CheckContact ImpulseCheck ReachCheck'),
       (COST,'TripBudget DepartureFeedback','TripCheck TripReplay DepartureCheck')]:
        for name in names.split():add(rev,'SkulPilot/src/',name+'.cs','src/')
        for name in tests.split():add(rev,'SkulPilot/tests/',name+'.cs','tests/')
    add(EVIDENCE,'research/platform-motion/','ReplayFlight.cs','tests/')
    for f in ['goal_support.py','exit_measure.py','motion_receipt.py','route_cycles.py','score_flight.py','support_transfers.py',
              'terrain_split.py','test_exit_measure.py','test_support.py']:
        add(EVIDENCE,'research/platform-motion/',f,'tools/')
    for f in ['inspect_contacts.py','score_motion.py','replay_trips.py','test_motion_evidence.py']:
        add(EVIDENCE,'SkulPilot/tests/',f,'tools/')
    base=Path(__file__).resolve().parent
    for f,to in [('check_kit.py','verify.py'),('KIT.md','README.md')]:
        member(to,(base/f).read_bytes(),dict(file=f))
    inputs['manifest.json']=json.dumps(dict(format='motion-research-v1',files=sources),ensure_ascii=False,sort_keys=True,indent=1).encode('utf8')
    with zipfile.ZipFile(dest,'x')as z:
        for k in sorted(inputs):
            info=zipfile.ZipInfo(k,(2026,12,27,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(info,inputs[k])
    with zipfile.ZipFile(dest,'r')as z:assert z.testzip()is None and all(z.read(k)==v for k,v in inputs.items())
    print(len(inputs),dest.stat().st_size,hashlib.sha256(dest.read_bytes()).hexdigest())
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('repository',type=Path);p.add_argument('output',type=Path);a=p.parse_args()
    archive(a.repository,a.output)
