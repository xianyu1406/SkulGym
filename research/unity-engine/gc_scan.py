"""Re-read timing columns for the explicitly matched split only."""
from allocator_profile import verify,sha,read
from evidence import Trace
from gc_window import summarize,pair
from pathlib import Path
import json,os,sys,csv,collections
import numpy as np

def extract(e):
    plan=next((e/'方法').glob('196-*.md'))
    pins=e/'核验/reserved_blocks27.json';proof=read(pins);members=collections.defaultdict(list)
    for name,digest in proof['studies'].items():
        verify(sha(e/'核验'/(name+'_report.json'))==digest,'source change')
    for o in proof['data']:
        members[o['case'],o['width'],o['depth']].append(o)
    rows=[];controls=0
    for key,cohort in sorted(members.items()):
        frames=[];prior=None
        for o in cohort:
            p=e/'实验'/o['label']/('slot%02d'%o['slot'])
            verify(sha(p/'meter-000.f64')==o['trace'] and sha(p/'heap-000.tsv')==o['source'],'measurement change')
            t=Trace(p)
            with (p/'heap-000.tsv').open(encoding='utf-8-sig')as h:record=list(csv.DictReader(h,delimiter='\t'))
            gc=t('gc0');time=t('stamp')
            verify(np.all(np.diff(gc)>=0)and np.all(gc==gc.astype('i8'))and
                t.layout['role']=='engine'and t.num==120*len(record),'observed counters')
            verify(prior is None or np.array_equal(prior,t('mask')),'not the same controls')
            prior=t('mask').copy()
            dif=[int(gc[int(v['tick'])])-int(v['gc'])for v in record]
            # The sparse reading is taken just before the per-control witness.
            verify(all(n>=0 for n in dif),'collection counter reversed during read')
            intervals=np.diff(time)*1e6/t.frequency
            controls+=t.num
            frames.append(dict(work='/'.join(map(str,key)),case=o['case'],width=o['width'],depth=o['depth'],
                batch=o['label'],id=o['trace'],slot=o['slot'],cpu=sorted(read(p/'placement.json')['actual']),
                count=int(gc[-1]-gc[0]),different=sum(n!=0 for n in dif),interval=intervals.tolist(),
                indices=np.flatnonzero(np.diff(gc)>0).tolist()))
        rows.extend(pair(frames))
    verify(controls==2160000 and len(rows)==240,'expected group')
    return dict(schema='collection-windows/v1',proposal=sha(plan),reference=sha(pins),code=sha(Path(__file__)),
         method=sha(Path(__file__).with_name('gc_window.py')),rows=rows,summary=summarize(rows),
         limits='Adjacent host intervals around increments, not exclusive collector timing. Independent batch medians may be absent. No game-time or training-speed counterfactual.')
if __name__=='__main__':
    e=Path(os.environ['SKUL_EVIDENCE']);target=sys.argv[1]
    verify(target.isascii()and target.isidentifier(),'label')
    v=extract(e)
    f=e/'核验'/(target+'.json')
    if f.exists():verify(v==read(f),'recompute')
    else:
        with f.open('x',encoding='utf8')as out:json.dump(v,out,ensure_ascii=False,allow_nan=False,sort_keys=True,indent=1)
    print(v['summary'])
