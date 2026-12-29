"""Generate a three-way, offline-only replay from pinned source and reader versions."""
from pathlib import Path
import sys
from derive_ranking import pin,replace_once,write,HERE


def derive(folder):
    if not folder.is_dir() or folder.resolve()!=folder or HERE.parent in folder.parents or folder==HERE.parent:
        raise ValueError("provide a separate output folder")
    source=pin(HERE.parent/"src/ContactPlanner.cs","2b9763bd6fe623b93cf55550af04f973a3cac380e1237fb65fa1aaabe8821ea6")
    source=replace_once(source,"move=new Move();landing=b;","""move=new Move();landing=b;
            if(breadth>1&&selection!=null)selection.Start();""")
    source=replace_once(source,"if(rank<best){best=rank;move=m;landing=land;}",
        """if(breadth>1&&selection!=null)selection.Record(m,land,rank);
                            if(rank<best){best=rank;move=m;landing=land;}""")
    source=replace_once(source,"""if(!Fly(start,d,ref a,0,.965f,out temp))move.cost+=21;
                if(!Fly(start,d,ref c,0,1.035f,out temp))move.cost+=21;""","""bool lower=Fly(start,d,ref a,0,.965f,out temp);
                if(!lower)move.cost+=21;
                bool upper=Fly(start,d,ref c,0,1.035f,out temp);
                if(!upper)move.cost+=21;
                if(selection!=null&&remainingBudget>0)
                    Rescore(b,d,best,(lower?0:1)+(upper?0:1),ref move,ref landing);""")
    source=replace_once(source,"""if(result.depth==0)result.first=m;
                    result.depth++;extensions++;""",
       """if(routeSteps!=null)routeSteps.Record(result.depth,pose,m,end,Duration(pose,m,d));
                    if(result.depth==0)result.first=m;
                    result.depth++;extensions++;""")
    write(folder/"BoundedPlanner.cs",source)
    s=pin(HERE/"ReadRouteCheckpoint.cs","12bac004499fb15c67f946897f178172bc40945376296dfe54de050ef353c34e")
    s=replace_once(s,"internal ContactPlanner.Plan actual,off;","""internal ContactPlanner.Plan actual,off;
            internal RouteBudget.Data[] assessed;
            internal float walk;
            internal int heading,wall;""")
    s=replace_once(s,"ContactPlanner same=p.Fork(true),off=p.Fork(false);",
       """ContactPlanner same=p.Fork(true),off=p.Fork(false);
                var arms=RouteBudget.Copies(p);""")
    marker='Require.Check(t.actual.Equals(duplicate),"duplicate controller disagreement");'
    s=replace_once(s,marker,marker+"""
                t.walk=d.walk;
                t.heading=b.facing;
                t.wall=b.wall?1:0;
                t.assessed=RouteBudget.Replay(p,t,arms,b,d);""")
    write(folder/"BoundedReader.cs",s)


if __name__=="__main__":
    derive(Path(sys.argv[1]))
