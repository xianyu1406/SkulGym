"""Independent key-state transition audit on a closed resource-ledger cut.

Count only verifiable meter records. Do not infer observation coverage for
closed-loop histories that recorded actions but no per-input readback.
"""
from engine_run import *
import csv
import numpy as np

def key_edges(masks,prior):
    v=np.asarray(masks,dtype='i8')
    previous=np.empty_like(v);previous[0]=prior;previous[1:]=v[:-1]
    return v&~previous,previous&~v
def account(file):
    home=file.parent;episode=int(file.stem.split('-')[1]);sub=home/('e%03d'%episode)
    fmt=file.with_suffix('.layout').read_text(encoding='utf-8-sig').splitlines()
    columns=fmt[0].split();index={k:i for i,k in enumerate(columns)}
    must(fmt[3]=='Null'and len(index)==len(columns),'layout')
    if file.stat().st_size==0:return dict(n=0,complete=False,errors={'empty':1})
    raw=np.memmap(file,dtype='<f8',mode='r').reshape(-1,len(columns))
    entry=sub/'entry.json'if(sub/'entry.json').exists()else home/'entry.json'
    previous=int(read(entry).get('held',0))if entry.exists()else 0
    prior_tick=None;issues=Counter();first={};act=hashlib.sha256()
    edges=Counter()
    for off in range(0,len(raw),32768):
        a=raw[off:off+32768]
        c=lambda k:a[:,index[k]]
        def flag(label,values):
            failed=np.flatnonzero(values)
            if len(failed):
                issues[label]+=len(failed)
                first.setdefault(label,off+int(failed[0]))
        m=c('mask').astype('<i4')
        act.update(m.tobytes())
        flag('order',c('tick')!=np.arange(off,off+len(m)))
        flag('range',(c('mask')!=m)|(m<0)|(m>=262144)|((m&3)==3)|((m&12)==12))
        flag('bits',c('sampled')!=262143);flag('held',c('held')!=m)
        down,up=key_edges(m,previous)
        flag('pressed',c('pressed')!=down);flag('released',c('released')!=up)
        flag('bind',c('unity')!=c('bind'));flag('step',c('unityNext')!=c('unity')+1)
        flag('discontinuity',np.r_[False if prior_tick is None else c('unity')[0]!=prior_tick,np.diff(c('unity'))!=1])
        flag('sensor',c('readerr')!=0)
        previous=int(m[-1]);prior_tick=int(c('unityNext')[-1])
        edges.update(pressed=int(np.count_nonzero(down)),released=int(np.count_nonzero(up)))
    source=None
    for p in [home/('sample-%03d/actions.bin'%episode),sub/'requested.bin',home/'actions.bin']:
        if p.is_file():
            with p.open('rb')as r:x=r.read(4*len(raw))
            if len(x)!=4*len(raw)or hashlib.sha256(x).hexdigest()!=act.hexdigest():issues['saved_mask_stream']+=1
            source=p.relative_to(home).as_posix();break
    expected=None
    if (sub/'result.json').is_file():
        r=read(sub/'result.json')
        expected=r.get('frames',r.get('end'))
    elif (home.parent/'micro.json').is_file():expected=read(home.parent/'micro.json')['frames']
    if expected is not None and len(raw)!=expected:issues['extent']+=1
    return dict(n=len(raw),complete=not issues and expected==len(raw),mode=fmt[4],episode=episode,
          verified_actions=source,key_changes=edges,errors=issues,first=first,masks=act.hexdigest())
def inventory(cut,tag):
    e=envroot('SKUL_EVIDENCE');d=e/'成本'/slug(cut);out=e/'核验'/slug(tag);out.mkdir()
    must(read(d/'summary.json')['table']==sha(d/'attempts.csv'),'ledger')
    data={};total=Counter();errors=Counter();lost=[]
    with (d/'attempts.csv').open(encoding='utf-8-sig',newline='')as f:
        for trial in csv.DictReader(f):
            p=e/'实验'/trial['tag']
            must(sha(p/'safety.json')==trial['safety'],'safety checksum')
            episodes={}
            for name in p.glob('slot*/meter-*.f64'):
                answer=account(name);episodes[name.relative_to(p).as_posix()]=answer
                errors.update(answer['errors'])
                total['traces']+=1;total['observed']+=answer['n']
                total['complete']+=int(answer['complete'])
                if answer.get('verified_actions'):total['also_file']+=answer['n']
                if answer['complete']:total['checked_frames']+=answer['n']
            if episodes:
                data[p.name]=episodes
            elif int(trial['frames']):lost.append(dict(name=p.name,frames=int(trial['frames']),mode=trial['mode']))
    summary=dict(ledger=cut,counts=total,errors=errors,no_meter=lost,unmetered=sum(x['frames']for x in lost),
           cost_ledger=sha(d/'attempts.csv'),code=sha(Path(__file__)))
    save(out/'coverage.json',summary);save(out/'per-episode.json',data)
    print('PASS audit computation',dict(total),'unmetered',summary['unmetered'],'mismatch events',dict(errors))
if __name__=='__main__':inventory(*sys.argv[1:3])
