"""Verify a pure Python, game-neutral audit against the original per-frame input observer."""
from engine_run import *
from session_contract import Window,Buttons,audit_buttons,boundaries
from time_review import Trace,table
from key_review import ALL
from collections import Counter

def replay(home,i):
    t=Trace(home,i)
    columns=[t(k)for k in 'mask held pressed released inputSeen inputDuplicate inputClear inputBefore inputLast'.split()]
    entry=read(t.folder/'entry.json');previous=entry['held']
    bits=(Buttons(j,*(int(k)for k in row))for j,row in enumerate(zip(*columns,strict=True)))
    answer=audit_buttons(bits,ALL,previous)
    q={k:float(v)for k,v in table(home/('epoch-%03d.tsv'%i)).items()if k!='mode'}
    return answer,dict(unscaled=Window(q['baseUnscaledStart'],q['baseUnscaledEnd'],q['unscaledStart'],q['unscaledEnd']),
         managed=Window(q['wallStart'],q['wallEnd'],q['managedStart'],q['managedEnd']),
         policy=Window(q['wallStart'],q['wallEnd'],q['policyStart'],q['policyEnd']))
def compute(key,out):
    e=envroot('SKUL_EVIDENCE');raw=e/'核验'/slug(key)/'keys.json';index=read(raw)
    groups={};notes=Counter()
    for name,rows in index['cases'].items():
        home=e/'实验'/name/'slot01';series=[];signals=[]
        for j,ref in enumerate(rows):
            must(ref['identity']==sha(home/('meter-%03d.f64'%j)),'input identity')
            item,clocks=replay(home,j)
            must(item['n']==ref['n']and item['counts'].get('raw_edge',0)==ref['raw_discrepancies'],'raw edge audit')
            must(item['counts'].get('observed_clear',0)==ref['cleared_ticks'],'clear audit')
            must(item['native_history_ok']==(not ref['unresolved']),'direct history audit')
            signals.append(item);series.append(clocks)
            notes['inputs']+=item['n'];notes['episodes']+=1
            notes.update(item['counts'])
        tests={k:list(boundaries((a[k]for a in series),tolerance=.005))for k in series[0]}
        for k,q in tests.items():notes[k+'_rollback']+=sum(x['backwards']for x in q)
        groups[name]=dict(rows=signals,tests=tests)
    save(e/'核验'/(slug(out)+'.json'),dict(groups=groups,observed=notes,script=sha(Path(__file__)),check=sha(here/'session_contract.py'),
        fingerprint=sha(raw),scope='Unscaled time and realtime have separate raw sources. Tolerance compensates for float quantization and is not applied to clock rollbacks.'))
    print('PASS second computation',dict(notes))
if __name__=='__main__':compute(*sys.argv[1:3])
