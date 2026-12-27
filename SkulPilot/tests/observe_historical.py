"""Only in the standalone replay program, observe both enabled and removed cases."""
from pathlib import Path
import hashlib,json,sys
dest=Path(sys.argv[1]).resolve()
if len(sys.argv) not in (2,3):raise ValueError("new destination and optional offline quote projection")
source=Path(__file__).resolve().parent/'HistoricalSolve.cs' if len(sys.argv)==2 else Path(sys.argv[2]).resolve()
if source.suffix!='.cs':raise ValueError("offline projection source")
stream_arg=2 if len(sys.argv)==2 else 5
code=source.read_text(encoding="utf-8-sig")
def patch(needle,value):
 global code
 if code.count(needle)!=1:raise ValueError("driver mismatch")
 code=code.replace(needle,value)
patch("static void Run(string dir, string wanted)", "static void Run(string dir, string wanted,RouteCheckpoint observed)")
patch("var other=plan.Fork(false);","""observed.Before(t,room,version,plan,body,goal,gx,d);
                        var duplicate=plan.Fork(true);
                        var other=plan.Fork(false);""")
patch("var alt=other.Solve(body,goal,gx,d);","""var sameResult=duplicate.Solve(body,goal,gx,d);
                        var alt=other.Solve(body,goal,gx,d);
                        observed.After(plan,live,duplicate,sameResult,other,alt);""")
patch("Run(args[0],args[1]);return 0;","""using(var observer=new RouteCheckpoint(new FileStream(args[CAPTURE_ARGUMENT],FileMode.CreateNew),RouteCheckpoint.Reconstructed))
            Run(args[0],args[1],observer);
        return 0;""".replace("CAPTURE_ARGUMENT",str(stream_arg)))
if dest.suffix!=".cs":raise ValueError("requires a new C# file")
with dest.open("x",encoding="utf8") as out:out.write(code)
print("source",hashlib.sha256(source.read_bytes()).hexdigest(),"generated",hashlib.sha256(dest.read_bytes()).hexdigest())
