"""Use actual meter traces and actual private-save replays to exercise the portable format."""
from engine_run import *
from tick_adapter import TraceAdapter,NativeReplay
from trace_exchange import write,inspect,compare
from tick_contract import contrast

def check(tag):
    e=envroot('SKUL_EVIDENCE');test=e/'核验'/slug(tag);test.mkdir()
    ref=e/'实验';tree=ref/'tree01/slot01/actions.bin'
    first=['window01_0','window01_5'];second=['fixed_restore01','fixed_restore02']
    inputs={k:TraceAdapter(ref/k/'slot01',tree) for k in first}
    inputs.update({k:NativeReplay(ref/k)for k in second})
    proofs={};scores=[]
    for key,t in inputs.items():
        p=test/(key+'.jsonl.gz')
        n,d=write(t,p);r=inspect(p)
        must(n==r['inputs'],'export')
        proofs[key]=dict(inputs=n,data=d,file=sha(p),coverage=r)
    for pair,fields in ((first,['hp','damage','px','py','physics','pre_seconds','rng']),(second,['hp','map','damage','x','y','items','gold','kills'])):
        a,b=pair
        direct=contrast(inputs[a],inputs[b],tuple(fields))
        portable=compare(test/(a+'.jsonl.gz'),test/(b+'.jsonl.gz'),fields)
        must(direct==portable,'discrepancy lost in conversion')
        scores.append(dict(source=pair,fields=fields,comparison=portable))
        print('MATCH TRANSFER',a,b,portable['common'],portable['matched_declared_projection'],portable['initial_differences'],portable['first_difference'])
    must(scores[0]['comparison']['matched_declared_projection']and not scores[1]['comparison']['matched_declared_projection'],'positive and negative')
    save(test/'verification.json',dict(utc=stamp(),files=proofs,results=scores,version=sha(Path(__file__)),
       protocol={k:sha(here/k)for k in ['trace_exchange.py','tick_adapter.py','tick_contract.py','phase_gate.py']}))
    print('PASS observed streams',sum(q['inputs']for q in proofs.values()))
if __name__=='__main__':check(sys.argv[1])
