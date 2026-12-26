"""An external runtime client: send historical controls and account for an early native ending.
Use the high-difficulty input for transport validity only, not for comparison of wins.
"""
from native_port import *
from evidence import Trace
from array import array

def apply(tag):
    e=envroot('SKUL_EVIDENCE');src=e/'实验/longidx_mirror01/slot01/actions.bin';k='mirror'
    must(read(src.parent.parent/'manifest.json')['case']==read(e/'基准/design02.json')['cases'][k] and
        sha(src)==donor(k)['tape']and sys.byteorder=='little','source')
    seq=array('i');seq.frombytes(src.read_bytes())
    must(seq.itemsize==4 and 17280<=len(seq)<=120000,'extent')
    cap=len(seq)
    study=dict(inputs=sha(src),profile=sha(e/'基准/design02.json'),limit=cap,issued=stamp(),
        masks='960 individual actions per call, except a shorter final batch',wire='dual',host=sha(here/'native_port.py'),code=sha(Path(__file__)),
        target='Account for every unused action if the original engine ends early. No learning. This input can diverge from its donor.')
    save(e/'work'/(slug(tag)+'.api.json'),study)
    print('START',0,tag,stamp(),flush=True)
    denied=[]
    with NativePort(k,cap,wire='dual',label=tag)as port:
        start=port.reset_state
        must(start['difficulty']==10 and len(start['tech'])==12,'normal difficulty equipment and technology')
        for keys in ([],[3],[1<<18],[-2],[0]*961):
            try:port.step(keys)
            except (ValueError,RuntimeError):
                must(port.frame==0 and port.issued==0,'rejected locally');denied.append(True)
            else:raise RuntimeError('invalid action sent')
        while not port.done:
            a=port.frame;state=port.step(seq[a:min(a+960,cap)])
            must(state['frame']==port.frame and state['difficulty']==10,'response')
    must(port.verified and len(denied)==5,'closure')
    v=verify_run(tag);t=Trace(port.slot);coverage=v['packets']
    delivery=read(port.slot/'decode.json')
    must(delivery['dual']==coverage['packets']+1 and not delivery['field_errors'],'simultaneous verification')
    unused=coverage['unused'];unissued=cap-coverage['sent']
    must(coverage['used']+unused+unissued==cap and 0<=unused<960 and unissued>=0,'no duplicated tail')
    check=dict(source=sha(e/'work'/(tag+'.api.json')),receipt=sha(port.home/'port-check.json'),reference=sha(src),
       requested=cap,issued=coverage['sent'],unissued=unissued,unused_in_packet=unused,used=t.num,attempts_rejected=len(denied),
       terminal=port.terminal,frame_end=v['verified']['callbacks'],fixed=v['verified']['steps'],
       input_witness=t.facts()['checks'],dual_fields=delivery['dual_fields'],exact_fields=delivery['direct_equality'])
    save(e/'核验'/(tag+'_api.json'),check)
    print('PASS COMPLETE',tag,t.num,port.terminal,'unused',unused,'unissued',unissued,flush=True)
if __name__=='__main__':apply(sys.argv[1])
