"""Build a separate offline-only reader of real ground and joint proposals."""
from pathlib import Path
import hashlib
import sys

TESTS=Path(__file__).resolve().parent
SRC=TESTS.parent/"src"


def source(path, fingerprint):
    text=path.read_text(encoding="utf-8")
    if hashlib.sha256(text.encode()).hexdigest()!=fingerprint:
        raise ValueError("unexpected solver source")
    return text


def change(text,a,b):
    if text.count(a)!=1:
        raise ValueError("ambiguous source boundary")
    return text.replace(a,b)


def save(path, text):
    if path.exists():
        if path.read_bytes()!=text.encode():
            raise ValueError("existing offline output differs")
        return
    with path.open("x",encoding="utf8",newline="\n") as dst:
        dst.write(text)


def derive(folder):
    if not folder.is_dir() or folder.resolve()!=folder or SRC in folder.parents or folder==SRC:
        raise ValueError("independent existing output folder required")
    world=source(SRC/"MotionWorld.cs","cb5f70a8c138bc6d95bf7da3a2895f4f91dead87116320975b1a23c02bc8f525")
    world=change(world,"            int land=-1;","""            if(roofArm!=0 && dy>0 && !a.ceiling)
                Supplement(ref a,next,ref nextY);
            int land=-1;""")
    save(folder/"ClearanceWorld.cs",world)
    reader=source(TESTS/"ReadRouteCheckpoint.cs","12bac004499fb15c67f946897f178172bc40945376296dfe54de050ef353c34e")
    reader=change(reader,"internal ContactPlanner.Plan actual,off;","""internal ContactPlanner.Plan actual,off;
            internal CeilingReplay.GroundValue[] values;""")
    reader=change(reader,"ContactPlanner same=p.Fork(true),off=p.Fork(false);","""ContactPlanner same=p.Fork(true),off=p.Fork(false);
                var forks=CeilingReplay.Copies(p);
                long started=System.Diagnostics.Stopwatch.GetTimestamp();""")
    reader=change(reader,"var duplicate=same.Solve(b,t.goal,t.gx,d);","""long stop=System.Diagnostics.Stopwatch.GetTimestamp();
                var duplicate=same.Solve(b,t.goal,t.gx,d);""")
    text='Require.Check(t.actual.Equals(duplicate),"duplicate controller disagreement");'
    reader=change(reader,text,text+"""
                t.values=CeilingReplay.CompareGround(p,forks,t,b,d,stop-started);""")
    save(folder/"ClearanceReader.cs",reader)


if __name__=="__main__":
    if len(sys.argv)!=2:
        raise ValueError("pass the offline output directory")
    derive(Path(sys.argv[1]))
