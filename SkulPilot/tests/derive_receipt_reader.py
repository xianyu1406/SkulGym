"""Generate a paired replay with two explicitly different command columns.

Motion adaptation consumes yesterday's true input. The current alternative
decision consumes only the current pre-treatment key and current observation.
"""
from pathlib import Path
import hashlib,sys
root=Path(__file__).resolve().parents[1]
template=(root/'tests/ReplayWindow.cs').read_text('utf8')
def replace(a,b):
    global template
    if template.count(a)!=1:raise ValueError(a)
    template=template.replace(a,b)
replace('internal static class ReplayWindow','internal static class ReplayReceived')
replace('SGWIN001','SGWIN002')
replace('SGWO001A','SGWO002A')
replace('var point=Read(reader,worlds,i);var x=point.state;','''var point=Read(reader,worlds,i);var x=point.state;
            int unmodified=reader.ReadInt32();
            Need(unmodified>=0&&unmodified<16384,"pre-treatment command");''')
replace('actor=actor,command=point.key,held=x.held,','actor=actor,command=unmodified,held=x.held,')
replace('kind=notice.kind,command=point.key,previous=x.held,','kind=notice.kind,command=unmodified,previous=x.held,')
if template.count('previous=point.key;')!=1:raise ValueError("missing previous actual input")
if len(sys.argv)!=2:raise ValueError("Pass a destination for ReplayReceived.cs")
dest=Path(sys.argv[1])
if dest.name!="ReplayReceived.cs" or not dest.parent.is_dir():raise ValueError("output file")
if dest.is_file():
    if dest.read_text('utf8')!=template:raise ValueError("stale replay")
else:
    with dest.open('x',encoding='utf8',newline='\n')as g:g.write(template)
print(hashlib.sha256(dest.read_bytes()).hexdigest())
