"""Recompute action masks and agreement cutoffs independently from sealed study outputs."""
from engine_run import *
from action_contract import Agreement,evidence,omit_one_hold

def split(q):
    n=q['n']
    def run(first):
        if first is None:return n
        must(type(first)is int and 0<=first<n,'bad issue index')
        return first
    return Agreement(run(q['first_prior']),run(q['first_post']))
def verify(study,plan,dest):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(study)+'.json');q=e/'work'/(slug(plan)+'.json')
    report=read(p);spec=read(q)
    must(report['tape_plan']==sha(q),'changed tape plan')
    by={r[0]:r for r in spec['jobs']};results={};counts=Counter()
    for key,item in report['cases'].items():
        if not item['checked']:continue
        src=item['context'];extent=src['end'];position=item['index']
        root=e/'实验'/src['source']/'slot01/sample-000/actions.bin'
        must(sha(root)==src['tape'],'source')
        original=struct.unpack('<%di'%extent,root.read_bytes()[:4*extent])
        new,stop=omit_one_hold(original,index=position,button=32,allowed=2**18-1)
        must(stop==src['stop'],'press interval')
        original_pairs=[];counter_pairs=[]
        for row in src['runs']:
            record=by[row];f=Path(record[record.index('--tape')+1]);base=spec['roles'][row]=='keep'
            must(sha(f)==spec['input_sha'][row]and f.read_bytes()==struct.pack('<%di'%extent,*(original if base else new)),'control action')
            (original_pairs if base else counter_pairs).append(split(item['paired'][row]))
            counts['tapes']+=1
        z={}
        for name,u in item['windows'].items():
            result=evidence(position=position,horizon=int(name),originals=original_pairs,changed=counter_pairs,
                repeat_changed=split(item['omit_pair']),readback=item['observed'],safe=not item['flags'])
            must(u['accepted']==result['eligible'],'window')
            z[name]=result;counts['windows']+=1;counts['accepted']+=int(result['eligible'])
        results[key]=z
    save(e/'核验'/(slug(dest)+'.json'),dict(code=sha(Path(__file__)),tool=sha(here/'action_contract.py'),
         manifests=[sha(p),sha(q)],cases=results,controls=counts,
         scope='Independent arithmetic and bit audit from recorded tapes and divergence locations. Matching features and semantic identity still require the game adapter.'))
    print('INDEPENDENT ACTION WINDOWS',dict(counts))
if __name__=='__main__':verify(*sys.argv[1:4])
