"""Expose a post-solve *fork* in a separate generated offline reader."""
from pathlib import Path
import hashlib
import sys

src = Path(__file__).resolve().parent / "ReadRouteCheckpoint.cs"
text = src.read_text(encoding="utf8")
if hashlib.sha256(text.encode()).hexdigest() != "12bac004499fb15c67f946897f178172bc40945376296dfe54de050ef353c34e":
    raise ValueError("checkpoint reader changed")
for old, new in [
    ("internal ContactPlanner.Plan actual,off;", "internal ContactPlanner.Plan actual,off;\n            internal ContactPlanner preserved;\n            internal B before;\n            internal D motion;"),
    ('Require.Check(m.Position==m.Length,"trailing row data");',
     'Require.Check(m.Position==m.Length,"trailing row data");\n                t.preserved=p.Fork(true);t.before=b;t.motion=d;'),
]:
    if text.count(old) != 1:
        raise ValueError("ambiguous reader")
    text = text.replace(old, new)
dest = Path(sys.argv[1]).resolve()
if dest.name != "RefreshReader.cs" or dest.is_relative_to(src.parent.parent):
    raise ValueError("use a separate output directory")
if not dest.exists():
    with dest.open("x", encoding="utf8", newline="\n") as f:
        f.write(text)
if dest.read_text(encoding="utf8") != text:
    raise ValueError("existing result differs")
