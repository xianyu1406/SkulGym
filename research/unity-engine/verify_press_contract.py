"""Apply a dependency-free interval auditor to sealed binary32 input-library readings."""
from engine_run import *
from time_review import Trace,table
from press_contract import Press,audit
from collections import Counter

def stream(t):
    for i,z in enumerate(t('pressed')):
        mask=int(z)
        if not mask:continue
        d=int(t('inputDouble')[i])
        while mask:
            bit=(mask&-mask).bit_length()-1;mask&=mask-1
            yield Press(i,bit,float(t('pressedAt'+str(bit))[i]),bool(d&(1<<bit)))
def verify(source,out):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/(slug(source)+'.json');primary=read(p)
    reports={};total=Counter();tests=Counter()
    for name,v in primary['observations'].items():
        t=Trace(e/'实验'/slug(name)/'slot01');q=t.slot/'epoch-000.tsv'
        must(sha(q)==v['epoch']and sha(t.slot/'meter-000.f64')==v['meter'],'origin')
        start=float(table(q)['unscaledStart'])
        r=audit(stream(t),threshold=.5,precision='binary32',inclusive=False,origin=start,frequency=60)
        x=r['counts'];y=r['sensitivity'];z=v['total']
        must(x['events']==z['presses']and x['pairs']==z['paired']and x.get('backwards',0)==z['negative'],'coverage')
        if r['complete']:
            must(x['flag_mismatch']==z['native_flag_error']and y['distinct_predictions']==z['discriminating'],'flag agreement')
            must(all(y[k]==v['conflicts'][k]for k in ('step_first_timestamp','step_first_flag','round_end_timestamp','round_end_flag')),'model agreement')
        reports[name]=r;total.update(x);tests.update(y)
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(p),code=sha(Path(__file__)),tool=sha(here/'press_contract.py'),observations=reports,counts=total,models=tests))
    print('INDEPENDENT',dict(total),dict(tests))
if __name__=='__main__':verify(*sys.argv[1:3])
