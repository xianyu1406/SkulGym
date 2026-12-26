"""Estimate clock sensitivity only for keys linked to the declared action readers.
No assumed consumption or consequence, no action or timestamp replacement in game.
"""
from engine_run import *
from precision_review import timestamp_variants
from time_review import Trace,table
from streaming_delivery import Gate
from collections import Counter,defaultdict
import numpy as np

def count(pressed,double,clears,origin,others):
    a=Counter();rows=[];counterfactual=[0]*len(others)
    for i in range(2):
        bit=1<<i;at=np.flatnonzero(pressed&bit)
        a.update(presses=len(at),observed_double=int(np.count_nonzero(double&bit)),initial=int(bool(len(at))))
        if len(at)<2:continue
        delta=np.diff(at);target=((double[at[1:]]&bit)!=0)
        current=timestamp_variants(at,origin)
        values=np.diff(current['round_end']);pred=values<.5
        approximate=np.diff(current['step_first'])<.5
        near=delta==30;cleared=np.r_[0,np.cumsum((clears&bit)!=0)]
        reset=cleared[at[1:]+1]!=cleared[at[:-1]+1]
        a.update(pairs=len(target),with_reset=int(reset.sum()),at30=int(near.sum()),at30_double=int((near&target).sum()),
           exact=int(np.sum(values==.5)),local_errors=int((pred!=target).sum()),intermediate_errors=int((approximate!=target).sum()),
           relative_to_integer=int(np.sum((delta<30)!=target)))
        sensitive=np.zeros_like(target)
        for k,offset in enumerate(others):
            other=np.diff(timestamp_variants(at,offset)['round_end'])<.5
            diff=other!=pred
            counterfactual[k]+=int(diff.sum())
            sensitive|=diff
        a.update(possible=int(sensitive.sum()),sensitive_outside30=int((sensitive&~near).sum()))
        for j in np.flatnonzero((pred!=target)|sensitive|near):
            rows.append(dict(key=i,first=int(at[j]),second=int(at[j+1]),distance=int(delta[j]),reset=bool(reset[j]),
               observed=bool(target[j]),seconds=float(values[j]),sensitive=bool(sensitive[j])))
    return dict(counts=a,events=rows,change_by_offset=counterfactual)
def report(out,references,steady,prior):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');budget=Gate(e,d)
    if os.name=='nt':psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    src=e/'核验'/(slug(references)+'.json');v=read(src)
    sites=[x for x in v['views']['managed']['sites']if x['member']=='get_IsDoublePressed'and x['file']!='InControl.dll']
    must(len(sites)==2 and all(x['owner']=='Characters.Actions.Action'and x['method']=='Process'for x in sites),'observed readers')
    idx=d/'builds/financial14/src/AgentLink.cs';m=read(idx.parent.parent/'manifest.json')
    text=idx.read_text('utf-8-sig')
    must(sha(idx)==m['sources']['AgentLink.cs']and 'if(a==m.Left)return 0;'in text and 'if(a==m.Right)return 1;'in text,'key identifiers')
    regions=defaultdict(dict);sources={}
    def add(label,h,digest):
        budget.ensure()
        key=h.parent.name+'/'+h.name
        meta=h/'epoch-000.tsv';r=table(meta)
        must(not r['previous']and key not in regions[label],'single session only')
        regions[label][key]=(h,float(r['unscaledStart']),digest,sha(meta))
    for key in steady:
        q=e/'核验'/(slug(key)+'.json');panel=read(q);sources[key]=sha(q)
        for r in panel['reports']:
            for arm in r['rows']:add(panel['phase']+'_'+r['case'],e/'实验'/r['tag']/('slot%02d'%arm['slot']),arm['meter'])
    p=e/'核验'/(slug(prior)+'.json');sources[prior]=sha(p)
    for label,z in read(p)['files'].items():add('historical_action',e/'实验'/slug(label)/'slot01',z['source'])
    scores={}
    for name,rows in regions.items():
        entries={};counts=Counter()
        for ref,(h,offset,identity,ep)in rows.items():
            budget.ensure()
            t=Trace(h);must(sha(h/'meter-000.f64')==identity,'sealed data')
            rest=[x[1]for k,x in sorted(rows.items())if k!=ref]
            row=count(*(t(k).astype('i4')for k in ['pressed','inputDouble','inputClear']),offset,rest)
            row.update(ledger=identity,origin=offset,epoch=ep,frames=t.num)
            counts.update(row['counts']);counts.update(files=1,controls=t.num)
            entries[ref]=row
        scores[name]=dict(counts=counts,files=entries);print(name,dict(counts),flush=True)
    save(e/'核验'/(slug(out)+'.json'),dict(sources=sources,scanner=sha(src),code=sha(Path(__file__)),map=sha(idx),conditions=scores,
         scope='Two directional keys, adjacent actual press events within one process only. Each observed clock origin is applied offline to other recorded inputs in that group. No data imply a code path was executed, an in-game decision changed, or a probability of change.'))
if __name__=='__main__':report(sys.argv[1],sys.argv[2],sys.argv[4:],sys.argv[3])
