"""Decompose actual time without double-counting the in-engine and request intervals."""
from pathlib import Path
from statistics import geometric_mean
import json,math,sys

def require(v,s):
    if not v:raise ValueError(s)
def partition(r):
    n=r['n'];freq=r['frequency'];wall=r['elapsed']
    require(type(n)is int and n>0 and r['fixed']==r['callbacks']==n and r['strict']and r['proposal_off'],'unmatched workload')
    require(type(r['batch'])is int and 1<=r['batch']<=960 and r['calls']==math.ceil(n/r['batch']),'reply coverage')
    require(all(type(r[k])is int and r[k]>=0 for k in ('frequency','window_ticks','gap_ticks','span_ticks'))and freq>0,'ticks')
    a=r['window_ticks'];b=r['gap_ticks'];total=r['span_ticks']
    require(a>0 and a+b==total and math.isfinite(wall)and total/freq<=wall+.0001,'elapsed time')
    return dict(rate=n/wall,native=n*freq/a,per_frame=1e6*wall/n,update_us=a/freq*1.e6/n,
            between_us=b/freq*1.e6/n,other_us=(wall-total/freq)*1.e6/n,control_share=b/freq/wall)
def summarize(rows):
    result=[]
    for name in sorted({r['scene']for r in rows}):
        for batch in sorted({r['batch']for r in rows if r['scene']==name}):
            series=[r for r in rows if r['scene']==name and r['batch']==batch]
            require(len(series)==4 and [r['wire']for r in series]in (['text','bin','bin','text'],['bin','text','text','bin']),'not a balanced crossover')
            require(len({r['tape']for r in series})==len({r['n']for r in series})==1,'action identity')
            def measure(variant):
                items=[partition(row)for row in series if row['wire']==variant]
                return {k:geometric_mean(x[k]for x in items)if k in ('rate','native')else sum(x[k]for x in items)/len(items)for k in items[0]}
            a,b=measure('text'),measure('bin')
            delta={k:b[k]-a[k]for k in ('per_frame','update_us','between_us','other_us')}
            require(abs(delta['per_frame']-delta['update_us']-delta['between_us']-delta['other_us'])<1e-6,'non-additive')
            result.append(dict(scene=name,batch=batch,text=a,binary=b,rate_ratio=b['rate']/a['rate'],update_ratio=b['native']/a['native'],change_us=delta))
    return result
def collect(key,path):
    from engine_run import envroot,read,sha,save
    from evidence import Trace
    import numpy as np
    e=envroot('SKUL_EVIDENCE');source=e/'核验'/(key+'_review.json');s=read(source)
    audit=e/'核验/wire_watch26_review.json';dual=read(audit)
    require(s['conformant']and dual['conformant']and s['bridge']==dual['bridge']and not dual['errors'],'prior match')
    checks=sum(v['values']for v in dual['samples']);exact=sum(v['exact']for v in dual['samples'])
    rows=[]
    for item in s['samples']:
        folder=e/'实验'/item['label']/'slot01'
        file=e/'work'/(key+'-receipts')/(item['label']+'.verified.json');v=read(file);z=v['stats']
        require(sha(file)==item['receipt']and v['eligible']and z['lanes'][0]['meter']==sha(folder/'meter-000.f64'),'metadata')
        t=Trace(folder);a=t('stamp').astype(np.int64);b=t('endstamp').astype(np.int64)
        require(np.all(a[1:]>=b[:-1])and np.all(b>=a),'clock')
        row=dict(scene=item['case'],wire=item['format'],batch=item['batch'],calls=v['measure']['replies'],n=t.num,
            fixed=z['fixed_steps']if 'fixed_steps'in z else z['steps'],callbacks=z['callbacks'],frequency=t.frequency,elapsed=z['active'],
            window_ticks=int(np.sum(b-a)),gap_ticks=int(np.sum(a[1:]-b[:-1])),span_ticks=int(b[-1]-a[0]),
            strict=v['eligible'],proposal_off=z['lanes'][0]['zero_ai'],tape=z['lanes'][0]['masks'],id=sha(file))
        q=partition(row)
        require(math.isclose(q['rate'],item['rate'])and math.isclose(q['native'],item['engine']),'unit conversion')
        rows.append(row)
    result=summarize(rows)
    for item in result:
        orig=next(z for z in s['contrasts']if item['scene']==z['case']and item['batch']==z['batch'])
        require(math.isclose(item['rate_ratio'],orig['effect']['rate']),'comparison')
    save(path,dict(schema='fixed-reply-window/1',program=s['bridge'],observed=sha(source),checked=sha(audit),
                   values=checks,exact=exact,items=rows,comparison=result))
def check(path):
    v=json.loads(Path(path).read_bytes());rows=v['items']
    require(v['schema']=='fixed-reply-window/1'and len({x['id']for x in rows})==len(rows)and
         v['exact']==v['values']==368*18002 and v['comparison']==summarize(rows),'evidence')
    for q in v['comparison']:
        print(q['scene'],q['batch'],*[round(q[k]['rate'],2)for k in ('text','binary')],round(100*(q['rate_ratio']-1),3),
             'native delta %',round(100*(q['update_ratio']-1),3),'gap us',round(q['change_us']['between_us'],1))
    return v
if __name__=='__main__':check(sys.argv[1])
