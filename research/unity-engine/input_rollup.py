"""Reconcile economic denominators with available readback, without retroactive approval.
Classify requested and applied inputs, adjacent-bit edges and actual input clears separately.
"""
from engine_run import *
from delivery_audit import key_edges
from key_review import compare,ALL
import numpy as np
import csv

def diagnose(file,n):
    h=file.parent;idx=int(file.stem.split('-')[1])
    cols=file.with_suffix('.layout').read_text('utf-8-sig').splitlines()[0].split()
    native='inputClear'in cols
    values=np.memmap(file,dtype='<f8',mode='r').reshape(-1,len(cols))
    must(n==len(values),'input length')
    entry=h/('e%03d'%idx)/'entry.json'
    if not entry.exists():entry=h/'entry.json'
    prior=read(entry).get('held',0)if entry.exists()else 0
    keys=Counter();first={};examples=[]
    for cursor in range(0,n,32768):
        slice0=values[cursor:cursor+32768]
        def col(k):return slice0[:,cols.index(k)].astype('i8')
        pressed=col('pressed');released=col('released');held=col('held')
        expected,up=key_edges(held,prior)
        bad=(pressed!=expected)|(released!=up)
        identified=np.zeros_like(bad)
        if native:
            flags=col('inputClear')
            audit=compare(held,pressed,released,prior,flags,col('inputBefore'),col('inputLast'))
            critical=(col('inputSeen')!=ALL)|(col('inputEnabled')!=ALL)|(col('inputDuplicate')!=0)|(col('inputTime')!=col('unity'))
            for k,v in audit.items():
                if not k.startswith('raw_'):critical|=v
            identified=bad&~critical&(flags!=0)
            keys['native_conflict']+=int(critical.sum())
            keys['cleared_ticks']+=int((flags!=0).sum())
        for k,v in [('adjacent',bad),('with_native_clear',identified),('unresolved_edge',bad&~identified)]:
            at=np.flatnonzero(v)
            if len(at):
                keys[k]+=len(at);first.setdefault(k,cursor+int(at[0]))
        for i in np.flatnonzero(bad)[:max(0,8-len(examples))]:
            examples.append(dict(tick=cursor+int(i),observed_clear=bool(identified[i])))
        prior=int(held[-1])
    return dict(native_history=native,counts=keys,first=first,examples=examples)

def audit(cut,delivery,dest):
    e=envroot('SKUL_EVIDENCE');c=e/'成本'/slug(cut);d=e/'核验'/slug(delivery)
    a=read(c/'summary.json');index=read(d/'coverage.json');complete=read(d/'per-episode.json')
    must(index['cost_ledger']==a['table']==sha(c/'attempts.csv'),'ledger cutoff')
    with (c/'attempts.csv').open('r',encoding='utf-8-sig',newline='')as src:rows=list(csv.DictReader(src))
    total=Counter();fail=Counter();recheck=Counter();notes={}
    for row in rows:
        name=slug(row['tag']);root=e/'实验'/name;traces=complete.get(name,{})
        counted=int(row['frames'])if row['status']in ('completed','gated','native','scratch')else 0
        total['framed']+=counted
        rows0=0;extra=0
        for f,r in sorted(traces.items()):
            file=root/f
            must(file.resolve().is_relative_to(root.resolve())and file.is_file(),'observation path')
            n=r['n'];total['metered']+=n
            complete_run=(counted>0)
            if complete_run:rows0+=n
            else:extra+=n
            fail.update(r['errors'])
            native='inputClear'in file.with_suffix('.layout').read_text(encoding='utf-8-sig').splitlines()[0].split()
            if native:total['with_history_probe']+=n
            if r['complete']:total['raw_complete']+=n
            elif complete_run:total['not_raw_complete']+=n
            if n and (native or not r['complete']):
                res=diagnose(file,n)
                recheck.update(res['counts'])
                if not r['complete']or res['counts'].get('native_conflict'):
                    notes[name+'/'+f]=dict(n=n,complete_series=complete_run,adjacent_pass=r['complete'],**res)
        if counted:
            if traces:must(rows0==counted,'recorded frames outside cost ledger '+name)
            else:total['unobserved']+=counted
        total['partial']+=extra
    must(total['metered']==index['counts']['observed']and total['unobserved']==index['unmetered']and
         total['raw_complete']==index['counts']['checked_frames']and total['framed']==a['measured_frames'],'input counts')
    must(total['framed']+total['partial']==total['unobserved']+total['metered'],'conservation')
    must(total['raw_complete']+total['not_raw_complete']+total['unobserved']==total['framed'],'episode accounting')
    must(recheck['adjacent']==recheck['with_native_clear']+recheck['unresolved_edge'],'event accounting')
    save(e/'核验'/(slug(dest)+'.json'),dict(totals=total,raw_fields=fail,edge_frames=recheck,notable=notes,source=sha(Path(__file__)),
        cost=sha(c/'summary.json'),delivery=sha(d/'per-episode.json'),limits='Rows, ticks and whole-episode validation are different units. No result with missing direct history is treated as explained.'))
    print('PASS all observed and missing inputs',dict(total))
    print('raw fields',dict(fail),'distinct event frames',dict(recheck))
if __name__=='__main__':audit(*sys.argv[1:4])
