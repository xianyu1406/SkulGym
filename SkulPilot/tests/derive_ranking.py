"""Produce offline-only instrumentation from named immutable solver sources."""
from pathlib import Path
import hashlib
import sys

HERE=Path(__file__).resolve().parent


def pin(path,value):
    raw=path.read_text("utf8")
    if hashlib.sha256(raw.encode()).hexdigest()!=value:
        raise ValueError("unexpected source")
    return raw


def replace_once(text,needle,value):
    if text.count(needle)!=1:
        raise ValueError("ambiguous marker")
    return text.replace(needle,value)


def write(dest,text):
    if dest.is_file():
        if dest.read_bytes()!=text.encode():
            raise ValueError("inconsistent generated source")
    else:
        with dest.open("x",encoding="utf8",newline="\n") as stream:
            stream.write(text)


def make(folder):
    if not folder.is_dir() or folder.resolve()!=folder or HERE.parent in folder.parents or folder==HERE.parent:
        raise ValueError("independent output folder")
    code=pin(HERE.parent/"src/ContactPlanner.cs","2b9763bd6fe623b93cf55550af04f973a3cac380e1237fb65fa1aaabe8821ea6")
    code=replace_once(code,"move=new Move();landing=b;","""move=new Move();landing=b;
            if(breadth>1&&capture!=null)capture.Start(b,after);""")
    code=replace_once(code,"if(rank<best){best=rank;move=m;landing=land;}",
         """if(breadth>1&&capture!=null)capture.Add(m,start,rank);
                            if(rank<best){best=rank;move=m;landing=land;}""")
    code=replace_once(code,"""if(!Fly(start,d,ref a,0,.965f,out temp))move.cost+=21;
                if(!Fly(start,d,ref c,0,1.035f,out temp))move.cost+=21;""",
         """int initial=remainingBudget;
                bool slow=Fly(start,d,ref a,0,.965f,out temp);
                if(!slow&&!omitPenalty)move.cost+=21;
                bool fast=Fly(start,d,ref c,0,1.035f,out temp);
                if(!fast&&!omitPenalty)move.cost+=21;
                if(capture!=null)capture.Receipt(initial,remainingBudget,slow,fast);""")
    write(folder/"RecordedPlanner.cs",code)
    recorded=pin(HERE/"ReadRouteCheckpoint.cs","12bac004499fb15c67f946897f178172bc40945376296dfe54de050ef353c34e")
    recorded=replace_once(recorded,"internal ContactPlanner.Plan actual,off;",
        "internal ContactPlanner.Plan actual,off;\n            internal ContactRanking.Record ranking;")
    recorded=replace_once(recorded,"ContactPlanner same=p.Fork(true),off=p.Fork(false);",
        """ContactPlanner same=p.Fork(true),off=p.Fork(false);
                ContactPlanner neutral=p.Fork(true);
                neutral.omitPenalty=true;
                p.capture=new ContactRanking.Observed();""")
    at='Require.Check(t.actual.Equals(duplicate),"duplicate controller disagreement");'
    recorded=replace_once(recorded,at,at+"""
                var alternative=neutral.Solve(b,t.goal,t.gx,d);
                t.ranking=ContactRanking.Assess(p,neutral,t,alternative,b,d);""")
    write(folder/"RecordedReader.cs",recorded)


if __name__=="__main__":
    make(Path(sys.argv[1]))
