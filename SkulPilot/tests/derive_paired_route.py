"""Build an offline paired-planner reader without changing the original reader's validation."""
from pathlib import Path
import sys,hashlib
ref=Path(__file__).resolve().parent/'ReadRouteCheckpoint.cs'
a=ref.read_text('utf8')
def add(marker,replacement):
 global a
 if a.count(marker)!=1:raise ValueError("specified reader revision required")
 a=a.replace(marker,replacement)
add('internal ContactPlanner.Plan actual,off;','''internal ContactPlanner.Plan actual,off,proposal;
            internal int oldAction,newAction,oldSteps,newSteps;
            internal bool declineOld,declineNew;''')
add('ContactPlanner same=p.Fork(true),off=p.Fork(false);','''ContactPlanner same=p.Fork(true),off=p.Fork(false);
                var alternative=p.ChangeDescent();''')
add('Require.Check(t.actual.Equals(duplicate),"duplicate controller disagreement");','''Require.Check(t.actual.Equals(duplicate),"duplicate controller disagreement");
                t.proposal=alternative.Solve(b,t.goal,t.gx,d);
                t.oldAction=ComparePlans.Key(t.actual,b,d);
                t.newAction=ComparePlans.Key(t.proposal,b,d);
                t.oldSteps=p.steps;t.newSteps=alternative.steps;
                t.declineOld=p.Limited;t.declineNew=alternative.Limited;''')
if len(sys.argv)!=2:raise ValueError("supply output path")
f=Path(sys.argv[1])
if f.name!='PairedRoute.cs':raise ValueError("expected PairedRoute.cs")
if f.is_file():assert f.read_text('utf8')==a
else:
 with f.open('x',encoding='utf8',newline='\n')as out:out.write(a)
print(hashlib.sha256(f.read_bytes()).hexdigest())
