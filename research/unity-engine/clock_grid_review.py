"""Read only the explicitly registered native clocks, admission windows, and worker costs."""
from engine_run import *
from collections import Counter,defaultdict
from evidence import Trace,readrows
import numpy as np

def distribution(trace):
    raw=trace('fixedNext')-trace('fixed')
    must(np.all(np.isfinite(raw))and np.all(raw>=0)and np.all(raw==np.floor(raw)),'steps')
    codes=trace('speed');n=trace.num
    must(len(codes)==n and np.all(trace('unityNext')-trace('unity')==1),'logical frame coverage')
    def collect(m):
        levels,counts=np.unique(raw[m].astype(int),return_counts=True)
        return {str(int(v)):int(z)for v,z in zip(levels,counts)}
    out=dict(zero=collect(codes==0),normal=collect(codes==1),other=collect((codes!=0)&(codes!=1)))
    must(sum(q for a in out.values()for q in a.values())==n,'coverage')
    return out

def accounts(index,out):
    e=envroot('SKUL_EVIDENCE');f=e/'核验'/(slug(index)+'.json');x=read(f)
    modes=defaultdict(lambda:defaultdict(Counter));warning=[];missing=[];records=0
    q_total=0;physical=0
    for r in x['episodes']:
        h=e/'实验'/r['key']
        if r['closure']!='closed':continue
        must(r['protect']==sha(h/'safety.json'),'guard')
        seen=native=0
        for slot in sorted(h.glob('slot*')):
            trace=Trace(slot)
            if trace.a is None:
                missing.append([r['key'],slot.name,trace.num]);continue
            hist=distribution(trace);records+=1;seen+=trace.num
            for k,v in hist.items():
                modes[r['mode']][k].update(v)
                native+=sum(int(step)*count for step,count in v.items())
            if hist['normal'].get('1',0)!=trace.num:warning.append(dict(key=r['key'],slot=slot.name,mode=r['mode'],observed=hist))
        must(seen==r['probes']and native==r['physics'],'run extent')
        q_total+=seen;physical+=native
    must(x['summary']['fixed']==physical and x['summary']['witnesses']==q_total,'declared totals')
    save(e/'核验'/(slug(out)+'.json'),dict(method=sha(Path(__file__)),parent=sha(f),summary=modes,missing=missing,
        unusual=warning,records=records,frames=q_total,physics=physical,
        scope='A zero or multiple fixed step count is kept at its actual input and clock label. Distribution is evidence of coverage, not proof of physical equivalence.'))
    print('CHECKED',records,q_total,physical,'exceptional streams',len(warning),'unmetered',len(missing))
    print(json.dumps(modes))
if __name__=='__main__':accounts(*sys.argv[1:3])
