"""Compare hot entry to its own cold start, final readouts and first decision samples.
Keep raw inequality distinct from diagnostics. Do not normalize data before controller use.
"""
from engine_run import *
from geometry_review import multiset
from prefix_gate import IDMap,check_pair
from time_review import Trace
import gzip,numpy as np

def check_run(p):
    opt=read(p/'manifest.json')['options']
    safe=read(p/'safety.json')
    must(not safe['faults']and safe['no_clients']and safe['save_unchanged']and safe['original_binaries_unchanged'],'closure')
    must(opt['extra'].get('LAB_WARM')=='1'and opt['slots']==1 and opt['mode']=='auto','expected repeated auto episodes')
    home=p/'slot01';master=None;prev=None;last=None;witness=[];changed=Counter();observed=Counter();migrated=Counter()
    first_streams=[];openings=[];spans=[]
    for i in range(opt['repeats']):
        a=Trace(home,i)
        entry=read(a.folder/'entry.json');out=a.latest
        with gzip.open(a.recording/'states.jsonl.gz','rb')as s:
            first=json.loads(next(s))
        must(first['frame']==entry['frame']==0 and len(entry)==368,'reset state')
        rows={k:first[k]for k in set(first)&set(entry)}
        if master is None:master=entry;last=first
        raw,diff=check_pair(master,entry,IDMap(),master['unityFrame'],entry['unityFrame'])
        geometry={k:'order'if multiset(k,master[k])==multiset(k,entry[k])else'content'
                  for k in ['tiles','segments']if k in diff}
        compact=sorted(k for k,v in rows.items()if entry[k]!=v)
        sample=sorted(k for k in first if first[k]!=last.get(k))
        carry=sorted(k for k in diff if prev is not None and entry[k]==prev.get(k))
        changed.update(diff);observed.update(sample);migrated.update(carry)
        at_start=[int(a('random'+l)[0])for l in 'ABCD']
        seed=hashlib.sha256(struct.pack('<4i',*at_start)).hexdigest()
        openings.append(seed)
        cmds=a('held').astype('<i4')
        if not first_streams:
            first_streams.append(cmds)
        count=min(len(first_streams[0]),len(cmds))
        mismatched=np.flatnonzero(first_streams[0][:count]!=cmds[:count])
        spans.append(int(mismatched[0])if len(mismatched)else count)
        witness.append(dict(i=i,entry=sha(a.folder/'entry.json'),terminal=sha(a.folder/'latest.json'),raw=sorted(raw),aligned=sorted(diff),
            matched_prior=carry,geometry=geometry,first_compact_changes=compact,changed_compact_vs_cold=sample,
            entry_rng=seed,shared_action_length=spans[-1],compact_keys=len(rows),first_compact_count=len(first)))
        prev=out
    return dict(rows=witness,entry_difference=changed,carried_previous=migrated,first_decision_difference=observed,
      distinct_initial_rng=len(set(openings)),prefix=spans)
def review(label,keys):
    e=envroot('SKUL_EVIDENCE');runs={}
    for name in keys:
        report=check_run(e/'实验'/slug(name));runs[name]=report
        print(name,len(report['rows']),'entry',dict(report['entry_difference']),'first',dict(report['first_decision_difference']),'initial_rng',report['distinct_initial_rng'],'prefix',report['prefix'][:8])
    save(e/'核验'/(slug(label)+'.json'),dict(cases=runs,source=sha(Path(__file__)),
       caution='First compact record is a subset. Cold-to-warm differences and matches with the previous final record are evidence, not adjudication of gameplay equivalence.'))
    print('PASS reset audit',len(runs))
if __name__=='__main__':review(sys.argv[1],sys.argv[2:])
