"""A second, retrospective readback path for original autonomous recordings.
Verify the one-step alignment against the meter before applying it to old data.
It does not invent a released field, callback count, or native key-clear observation.
"""
from __future__ import annotations
from engine_run import *
from collections import Counter
import gzip,csv,numpy as np
ALL=(1<<18)-1
def lag(observed,terminal):
    v=np.empty(len(observed),dtype=np.int64)
    must(len(v)>0,'empty observation')
    v[:-1]=observed[1:];v[-1]=terminal
    return v
def strict_int(a):
    must(np.isfinite(a).all()and np.equal(a,np.floor(a)).all(),'noninteger value')
    return a.astype('i8')
def expose(live):
    ready=live&1!=0
    with_enemy=ready&((live&8)!=0)
    fighting=with_enemy&((live&2)!=0)
    return dict(ready=ready,encounter=with_enemy,fighting=fighting,blocked=(live&32)!=0,dialogue=(live&64)!=0)
def indices(a):
    v=np.flatnonzero(a)
    return dict(n=len(v),first=int(v[0])if len(v)else None)
def prepare(h,j=0,check_meter=True):
    p=h/('sample-%03d'%j)if(h/('sample-%03d'%j)).exists()else h
    f=h/('e%03d'%j)
    m=read(h.parent/'manifest.json')['options'];must(m['mode']=='auto','requires autonomous decisions')
    header=read(p/'planmeta.json');keys=header['columns'].split()
    must(len(keys)==len(set(keys))==header['width']and keys[:3]==['frame','room','live'],'ledger columns')
    with gzip.open(p/'ledger.bin.gz','rb')as stream:records=np.frombuffer(stream.read(),'<f4').reshape(-1,len(keys))
    at=lambda k:strict_int(records[:,keys.index(k)])
    native=(h.parent/'checkpoint.json').is_file()
    if native:
        must(j==0 and not f.exists() and not check_meter,'mixed checkpoint layout')
        f=h;raw=read(h.parent/'checkpoint.json');facts=dict(raw,wall=raw['seconds'])
    else:facts=read(f/'result.json')
    end=read(f/'latest.json')
    tokens=np.fromfile(p/'actions.bin',dtype='<i4');n=len(tokens)
    must(len(records)==n==facts['frames']==end['frame']and np.array_equal(at('frame'),np.arange(n)),'frame chronology')
    sent=at('sent');must(np.array_equal(tokens,sent),'issued ledger')
    must(np.all((sent>=0)&(sent<=ALL)&((sent&3)!=3)&((sent&12)!=12)),'mask')
    values={k:lag(at(k),int(end[k]))for k in ['held','sampled','pressed']}
    alignment=None;source=None
    meter=h/('meter-%03d.f64'%j)
    if check_meter:
        paths=meter.with_suffix('.layout').read_text('utf-8-sig').splitlines()
        names=paths[0].split()
        mat=np.memmap(meter,dtype='<f8',mode='r').reshape(-1,len(names));must(len(mat)==n,'paired extent')
        alignment={k:int(np.count_nonzero(mat[:,names.index(k)]!=v))for k,v in values.items()}
        alignment['issued']=int(np.count_nonzero(mat[:,names.index('mask')]!=sent))
        source=sha(meter)
    else:must(not meter.is_file(),'unexpected metered history')
    moments={k:indices(v)for k,v in expose(at('live')).items()}
    issues=dict(held=int(np.sum(sent!=values['held'])),sampled=int(np.sum(values['sampled']!=ALL)),
            outside=int(np.count_nonzero(values['pressed']&~values['held'])))
    return dict(tag=h.parent.name,episode=j,frames=n,alignment=alignment,issues=issues,
        control_path=sha(p/'actions.bin'),ledger=sha(p/'ledger.bin.gz'),metadata=sha(p/'planmeta.json'),end=sha(f/'latest.json'),
        meter=source,checkpoint=native,live=moments,held_zero_lag_disagreements=int(np.count_nonzero(sent!=at('held'))),
        terminal_connected=bool(end['bindFrame']+1==end['unityFrame']),wall=facts['wall'],terminal=facts['terminal'],
        rate={k:v['n']/facts['wall']for k,v in moments.items()})
def verify(cut,output):
    e=envroot('SKUL_EVIDENCE');p=e/'核验'/slug(cut)/'coverage.json';meta=read(p)
    validation=[];earlier=[];omitted=[]
    for protocol in ('keylong01','cadence_join01','residence01'):
        for cmd in read(e/'work'/(slug(protocol)+'.json'))['jobs']:
            home=e/'实验'/cmd[0]/'slot01'
            opts=read(home.parent/'manifest.json')['options']
            for j in range(opts['repeats']):
                validation.append(prepare(home,j))
    summary=dict(checked=sum(x['frames']for x in validation),misaligned=sum(sum(x['alignment'].values())for x in validation),
        zero_lag_diff=sum(x['held_zero_lag_disagreements']for x in validation),held_issues=sum(sum(x['issues'].values())for x in validation),
        terminal_misses=sum(not x['terminal_connected']for x in validation))
    print('Aligned',summary)
    for r in meta['no_meter']:
        home=e/'实验'/slug(r['name'])/'slot01'
        if r['mode']!='auto':omitted.append(r);continue
        spec=read(home.parent/'manifest.json')['options'];total=0
        for j in range(spec['repeats']):
            x=prepare(home,j,False);total+=x['frames'];earlier.append(x)
        must(total==r['frames'],'input extent')
    valid=sum(x['frames']for x in earlier if not any(x['issues'].values())and x['terminal_connected'])
    unsupported=sum(x['frames']for x in omitted)
    evidence=dict(traces=len(earlier),read=sum(x['frames']for x in earlier),without_ledger=unsupported,
         input_issues={k:sum(x['issues'][k]for x in earlier)for k in ['held','sampled','outside']},
         full_segment_consistent=valid,terminal_misses=sum(not x['terminal_connected']for x in earlier))
    must(evidence['read']+unsupported==meta['unmetered'],'missing volume')
    save(e/'核验'/(slug(output)+'.json'),dict(alignment=summary,unmetered=evidence,alignment_cases=validation,receipts=earlier,
      left_out=omitted,script=sha(Path(__file__)),cut=sha(p),limits='Only historical logged states. The last observation comes from latest.json. No independent reconstruction of physics, native clearing, release, or callbacks for unmetered episodes.'))
    print('Historical',evidence)
    must(not summary['misaligned']and not summary['held_issues']and not summary['terminal_misses'],'not qualified to transfer the alignment')
if __name__=='__main__':verify(*sys.argv[1:3])
