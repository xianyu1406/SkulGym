"""Check the source manifest and run synthetic motion tests without Unity."""
from pathlib import Path
import argparse,hashlib,json,os,shutil,subprocess,sys,tempfile,time

CORE=["MotionFeedback.cs","MotionWorld.cs","ContactPlanner.cs","ReachEvidence.cs","ImpulseFeedback.cs"]
PROGRAMS={
    "MotorReplay":["MotionFeedback.cs"],
    "CheckContact":CORE,"ImpulseCheck":CORE,"ReachCheck":CORE,
    "DepartureCheck":["MotionFeedback.cs","DepartureFeedback.cs"],"TripCheck":["TripBudget.cs"],
    "TripReplay":["TripBudget.cs"],"ReplayFlight":["MotionFeedback.cs","MotionWorld.cs"]}
CHECKS=("MotorReplay","CheckContact","ImpulseCheck","ReachCheck","DepartureCheck","TripCheck")

def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def inspect(package):
    body=json.loads((package/"manifest.json").read_bytes())
    if body["format"]!="motion-research-v1":raise ValueError("package")
    for name,entry in body["files"].items():
        path=package/name
        if not path.resolve().is_relative_to(package) or path.is_symlink() or not path.is_file() or sha(path)!=entry["sha256"]:
            raise ValueError("content verification failed for "+name)
    return body
def run(cmd,cwd):
    r=subprocess.run(list(map(str,cmd)),cwd=cwd,capture_output=True,timeout=180,
            env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",PYTHONUTF8="1"),
            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    if r.returncode:
        raise RuntimeError((r.stdout+r.stderr).decode('utf8','replace')[-1200:])
    return (r.stdout+r.stderr).decode('utf8','replace').strip()

def build(package,target,compiler):
    if os.name=="nt" and compiler is None:
        compiler=Path(os.environ["WINDIR"])/"Microsoft.NET"/"Framework64"/"v4.0.30319"/"csc.exe"
    if compiler is None:compiler=shutil.which("mcs")
    if not compiler:raise RuntimeError('Need .NET Framework C# compiler or an installed Mono toolchain.')
    if not Path(compiler).is_file():raise FileNotFoundError(str(compiler))
    exes={}
    for name,units in PROGRAMS.items():
        targetfile=target/(name+".exe")
        sources=[package/"src"/q for q in units]+[package/"tests"/(name+".cs")]
        if os.name=="nt":
            command=[compiler,"/nologo","/optimize+","/codepage:65001","/utf8output","/nowarn:0649","/out:"+str(targetfile)]
        else:
            command=[compiler,"-optimize+","-nowarn:0649","-out:"+str(targetfile)]
        run(command+sources,package)
        exes[name]=targetfile
    return exes

def test(package,builddir,compiler):
    output={}
    exe=build(package,builddir,compiler)
    for key in CHECKS:
        command=[str(exe[key])] if os.name=="nt" else ["mono",str(exe[key])]
        output[key]=run(command,builddir)
        print(key,output[key])
    py=[sys.executable,"-I","-B","-S","-c",
        'import sys,unittest;sys.path.insert(0,".");suite=unittest.defaultTestLoader.discover(".",pattern="test_*.py");assert suite.countTestCases()>=11;sys.exit(0 if unittest.TextTestRunner().run(suite).wasSuccessful() else 1)']
    output['readers']=run(py,package/'tools')
    print(output['readers'][-124:])
    return output
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--compiler',type=Path)
    p.add_argument('--verify-only',action='store_true')
    p.add_argument('--output',type=Path,help='optional result JSON; must not exist')
    p.add_argument('--keep',type=Path,help='a fresh scratch directory in which to retain command-line tools')
    a=p.parse_args();package=Path(__file__).resolve().parent
    inputs=inspect(package);started=time.monotonic()
    print('Files verified',len(inputs['files']))
    if a.verify_only:return
    if a.keep:
        target=a.keep.resolve();target.mkdir(parents=True,exist_ok=False)
        measures=test(package,target,a.compiler)
    else:
        with tempfile.TemporaryDirectory(prefix='motion-research-')as folder:
            measures=test(package,Path(folder),a.compiler)
    if a.output:
        with a.output.open('x',encoding='utf8')as g:json.dump(
            dict(platform=sys.platform,manifest=sha(package/'manifest.json'),results=measures,seconds=time.monotonic()-started),
            g,indent=1,sort_keys=True,allow_nan=False)
if __name__=='__main__':main()
