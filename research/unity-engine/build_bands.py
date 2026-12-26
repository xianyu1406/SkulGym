"""Balance the on/off draw assignment across adjacent 120-frame periods.
Each independent start gets the complement of the previous schedule.
"""
from build_geometry import *
def bands(folder):
    inject_geometry(folder)
    def rotate(s):
        s=replace(s,'policy!="geometry"&&policy!="original"',
          'policy!="geometry"&&policy!="original"&&policy!="bands0"&&policy!="bands1"')
        return replace(s,'if(policy!="geometry")return true;','''if(policy=="bands0"||policy=="bands1"){
                    int b=step/120;
                    bool treatment=((b^(b/2))&1)==(policy=="bands1"?1:0);
                    if(!treatment)return true;
                }else if(policy!="geometry")return true;''')
    rewrite(folder/'src/GeometryTrial.cs',rotate)
def prepare(name,source):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE');proof=e/'核验'/(slug(source)+'.json');q=read(proof)
    must(q['clean']and all(row['kind']=='measure'and row['skipped']==0 and row['allowed']>0 for row in q['details']),'preceding census')
    prev=d/'builds/drawless26';m=read(prev/'engine-only.json')
    must(m['extension']['source']==sha(here/'support/GeometryTrial.cs.in')and m['extension']['script']==sha(here/'build_geometry.py'),'verified implementation')
    result=build(name,bands,('AgentLink.cs','BenchCore.cs','ClockEpoch.cs','GeometryTrial.cs'),
             dict(source=sha(here/'support/GeometryTrial.cs.in'),parent=sha(prev/'engine-only.json'),code=sha(Path(__file__)),screen=sha(proof)))
    a=read(result/'manifest.json')['sources'];b=read(prev/'manifest.json')['sources']
    must(set(a)==set(b)and [k for k in a if a[k]!=b[k]]==['GeometryTrial.cs'],'unchanged clock and content')
if __name__=='__main__':prepare(*sys.argv[1:3])
