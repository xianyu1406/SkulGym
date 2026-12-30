"""Generate a private offline replay reader from the previously used checkpoint contract."""
from pathlib import Path
import sys
import hashlib


def make(folder):
    source=Path(__file__).resolve().parent/"ReadRouteCheckpoint.cs"
    if not folder.is_dir() or folder.resolve()!=folder or source.parent.parent in folder.parents:
        raise ValueError("use an independent existing folder")
    data=source.read_text(encoding="utf8")
    if hashlib.sha256(data.encode()).hexdigest()!="12bac004499fb15c67f946897f178172bc40945376296dfe54de050ef353c34e":
        raise ValueError("reader version")
    for a,b in (("internal ContactPlanner.Plan actual,off;","""internal ContactPlanner.Plan actual,off;
            internal MotionWorld scene;
            internal B startPose;
            internal D values;"""),
             ('Require.Check(t.actual.Equals(duplicate),"duplicate controller disagreement");',
              """Require.Check(t.actual.Equals(duplicate),"duplicate controller disagreement");
                t.scene=p.Map;t.startPose=b;t.values=d;""")):
        if data.count(a)!=1:
            raise ValueError("reader fields")
        data=data.replace(a,b)
    f=folder/"DepartureInputs.cs"
    if f.exists():
        if f.read_bytes()!=data.encode():
            raise ValueError("existing independent version")
    else:
        with f.open("x",encoding="utf8",newline="\n")as handle:
            handle.write(data)


if __name__=="__main__":
    make(Path(sys.argv[1]))
