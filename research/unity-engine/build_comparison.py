"""Read-only rebuild audit of locally compiled lab controller overlays.

Two builds retain separate binary identities. Report every raw byte difference.
Never edit, normalize, patch or substitute a binary.
"""
from engine_run import *
import re

def span(label,start,count):
    return (label,start,start+count)
def locations(buf):
    must(buf.startswith(b'MZ'),'PE')
    offset=struct.unpack_from('<I',buf,60)[0]
    must(buf[offset:offset+4]==b'PE\0\0','signature')
    pattern=rb'<PrivateImplementationDetails>\{([0-9A-F]{8}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{4}-[0-9A-F]{12})\}'
    matches=list(re.finditer(pattern,buf))
    must(len(matches)==1,'unexpected generated metadata')
    match=matches[0];identifier=uuid.UUID(match[1].decode())
    must(buf.count(identifier.bytes_le)==1,'ambiguous embedded build identifier')
    return [span('COFF timestamp',offset+8,4),span('private generated type identifier',match.start(1),36),
            span('same identifier as binary GUID',buf.index(identifier.bytes_le),16)]
def compare(first,second):
    a,b=[read(p/'manifest.json')for p in [first,second]]
    must(a['sources']==b['sources']and a['compiler']==b['compiler'],'different compiler or sources')
    for p,v in [(first,a),(second,b)]:
        must(sha(p/'bin/SkulGym.dll')==v['dll'],'recorded compilation output')
        must({q.name:sha(q)for q in (p/'src').glob('*.cs')}==v['sources'],'source set')
    x,y=[(p/'bin/SkulGym.dll').read_bytes()for p in [first,second]]
    must(len(x)==len(y),'binary length')
    r=locations(x);must(r==locations(y),'metadata layout')
    changes=Counter()
    for i,(left,right)in enumerate(zip(x,y,strict=True)):
        if left==right:continue
        areas=[label for label,start,end in r if start<=i<end]
        changes[areas[0]if len(areas)==1 else'other']+=1
    return dict(first=a['dll'],second=b['dll'],compilation=a['compiler'],sources=len(a['sources']),bytes=len(x),
          exact_binary=x==y,byte_differences=changes,metadata_spans=r,unexplained=changes['other'],
          stage='raw data only, keep both compiler identities',inspector=sha(Path(__file__)))
if __name__=='__main__':
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    key,a,lab,b=sys.argv[1:5]
    result=compare(d/'builds'/slug(a),d/'temp'/slug(lab)/'builds'/slug(b))
    save(e/'核验'/(slug(key)+'.json'),result)
    print(result['sources'],result['bytes'],result['exact_binary'],dict(result['byte_differences']))
    must(result['unexplained']==0,'other byte differences require individual review')
