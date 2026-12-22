"""Diagnostic timing replays. Only external input plus the observed physical clock.
Never write a position, damage, RNG draw or target to reproduce a trace.
"""
from __future__ import annotations
from engine_run import *
from time_review import Trace,tapetest,table,intrinsic
from contact_review import proof
import numpy as np

def encode(delta,unscaled):
    if not (240<=len(delta)<=7200 and len(delta)==len(unscaled)):raise ValueError('sidecar length')
    values=np.column_stack((delta,unscaled)).astype('<f4')
    if not (np.isfinite(values).all()and (values>0).all()and(values<.25).all()):raise ValueError('unit clock range')
    return struct.pack('<ii',0x41545053,len(values))+values.tobytes()
def decode(data):
    magic,n=struct.unpack_from('<ii',data)
    if magic!=0x41545053 or len(data)!=8+n*8:raise ValueError('format')
    samples=np.frombuffer(data,dtype='<f4',offset=8).reshape(n,2)
    if encode(*samples.T)!=data:raise ValueError('round trip')
    return samples
def plan(key,build,labels,phases,until):
    root=envroot('SKUL_EVIDENCE');lab=envroot('SKUL_LAB')
    folder=root/'核验'/slug(key);folder.mkdir()
    must(1<=len(labels)<=12 and all(i in (0,1,2)for i in phases)and time.time()<until<=time.time()+86400,'bounds')
    runs=[];sealed={}
    for idx,label in enumerate(labels):
        raw=root/'实验'/slug(label);home=raw/'slot01';s=read(raw/'safety.json');t=Trace(home)
        must(not s['faults']and s['save_unchanged']and s['no_clients']and s['original_binaries_unchanged'],'source safety')
        must(t.end['mode']=='full' and t.layout['random'] and proof(home)['complete'],'scope')
        must(np.all(t('speed')==1)and len(set(t('room')))==1,'single room, normal speed')
        tapetest(t,home/'actions.bin')
        q=folder/label;q.mkdir()
        script=q/'inputs.bin';timer=q/'inputs.clock'
        shutil.copyfile(home/'actions.bin',script)
        # The stabilized comparator uses fixed logical time only on its lead-in.
        # Reconstruct that setting from its declaration, never from health or RNG.
        leading=int(t.spec['options']['extra'].get('LAB_SETTLE_AT',0))
        if t.spec['options']['extra'].get('LAB_NO_CAPTURE')!='1':leading=t.num
        native=t('unscaled').copy()
        native[:leading]=1./60.
        with timer.open('xb')as f:f.write(encode(t('delta'),native))
        check=decode(timer.read_bytes())
        must(np.array_equal(check[:,0],t('delta')) and script.stat().st_size==t.num*4,'aligned export')
        sealed[label]=dict(source=sha(home/'meter-000.f64'),tape=sha(script),clock=sha(timer),leading=leading,case=t.end['case'])
        for phase in phases:
            tag=slug(f'{key}_{idx}d{phase}')
            settings=dict(LAB_DETAIL='0',LAB_RANDOM='1',LAB_CALLBACKS='1',LAB_CLOCK='simulation',LAB_REPLAY_DELAY=str(phase))
            runs.append([tag,'--build',build,'--threads','1','--mode','full','--case',t.end['case'],'--tape',str(script),
                          '--batch','480','--frames',str(t.num),'--extra',json.dumps(settings,separators=(',',':'))])
    values=dict(driver=sha(here/'engine_run.py'),guard=sha(here/'resources.py'),capacity=sha(here/'capacity.py'),versions={build:sha(lab/'builds'/build/'bin/SkulGym.dll')},
        design=sha(root/'基准/design02.json'),jobs=runs,until=until,issued=stamp(),conditions=sealed,script=sha(Path(__file__)),
        purpose='One recorded interval per controlled input. Test Unity capture timing boundary versus native paced references. No new action, mutation of game objects or fixed-step override.')
    save(root/'work'/(key+'.json'),values);print('FROZEN recorded time',key,len(labels),len(runs))
def check(key):
    root=envroot('SKUL_EVIDENCE')
    q=read(root/'work'/(slug(key)+'.json'));result={}
    for job in q['jobs']:
        script=Path(job[job.index('--tape')+1])
        label=script.parent.name;proofs=q['conditions'][label]
        must(sha(script)==proofs['tape']and sha(script.with_suffix('.clock'))==proofs['clock'],'source identity')
        ref=Trace(root/'实验'/label/'slot01')
        d=root/'实验'/job[0];t=Trace(d/'slot01')
        must(sha(ref.slot/'meter-000.f64')==proofs['source'] and t.num==ref.num,'reference length')
        tapetest(t,script);f=t.facts()
        must(not any(f['checks'][k]for k in ('gaps','unread','held_errors','bind_errors','sensor_errors'))and proof(t.slot)['complete'],'tick coverage')
        readout=table(t.slot/'replay-clock.tsv')
        must(readout['samples']==readout['applied']==t.num and readout['restoredHz']==60,'application')
        diagnostics={}
        for k in ['delta','globalDt','speed','fixedDt','proposed','damage','hp','px','py']:
            x=t(k)-ref(k);bad=np.flatnonzero(x!=0)
            diagnostics[k]=dict(first=int(bad[0])if len(bad)else None,different=int(len(bad)),
                                      mae=float(np.abs(x).mean()),maximum=float(np.abs(x).max()))
        seen={k:int(t(k).sum())for k in ('fixedNext','fixed')}
        pair=intrinsic(ref,t)
        safety=read(d/'safety.json');must(safety['no_clients']and not safety['faults']and safety['save_unchanged']and safety['original_binaries_unchanged'],'shutdown')
        result[job[0]]=dict(registered=label,boundary=readout,inputs=t.num,rate=f['rate'],fixed=seen['fixedNext']-seen['fixed'],
            metrics=diagnostics,pairs=pair,full_script=f['checks'],logic=float(t('delta').sum()))
        print(job[0],label,'dt mean abs us',round(1e6*diagnostics['delta']['mae'],4),'global',round(1e6*diagnostics['globalDt']['mae'],4),
            'fixed mismatch',pair['groups']['physics']['changed'],'first observed',pair['first'],'damage',int(t.latest['damage']),'hp',t.latest['hp'])
    save(root/'核验'/key/'outcomes.json',result)
    print('PASS timing replay verification',len(result))
if __name__=='__main__':check(sys.argv[1])
