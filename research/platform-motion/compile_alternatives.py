"""Build an offline check from an existing reader. Never changes the live planner or an input file."""
from pathlib import Path
import os,subprocess,hashlib,sys

def clone(src,old,new):
    assert src.count(old)==1,old
    return src.replace(old,new)


def main(app,work):
    work.mkdir()
    root=Path(__file__).resolve().parent
    copy=work/"ReadRouteCheckpoint.cs"
    world=work/"MotionWorld.cs"
    original=(app/"tests/ReadRouteCheckpoint.cs").read_text("utf-8-sig")
    s=clone(original,"ContactPlanner same=p.Fork(true),off=p.Fork(false);","ContactPlanner snapshot=p.Fork(true);\n                ContactPlanner same=p.Fork(true),off=p.Fork(false);")
    s=clone(s,'Require.Check(m.Position==m.Length,"trailing row data");','Require.Check(m.Position==m.Length,"trailing row data");\n                DashAlternatives.Compare(t,snapshot,b,d);')
    copy.write_text(s,encoding="utf8")
    physics=(app/"src/MotionWorld.cs").read_text("utf-8-sig")
    physics=clone(physics,"suspended=offset<d.suspend;","suspended=offset<d.suspend;\n                    if(d.suspend==0)a.vy=0;")
    world.write_text(physics,encoding="utf8")
    solution=work/"Alternative.cs";solution.write_bytes((root/"DashAlternatives.cs.in").read_bytes())
    compiler=Path(os.environ["WINDIR"])/"Microsoft.NET/Framework64/v4.0.30319/csc.exe"
    program=work/"alternatives.exe"
    files=[app/"src"/(s+".cs")for s in ("MotionFeedback","ReachEvidence","HandoffFeedback","ContactPlanner",
               "ImpulseFeedback","LiftPreview","LandingTime","DashResponse","RouteCheckpoint")]
    args=[str(compiler),"/nologo","/optimize+","/nowarn:0649","/codepage:65001","/main:DashAlternatives","/out:"+str(program)]
    subprocess.run([*args,*map(str,files),str(copy),str(world),str(solution)],check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    print(hashlib.sha256(program.read_bytes()).hexdigest())
if __name__=="__main__":main(*map(Path,sys.argv[1:]))
