"""Independent attribution using the frozen decision ledger and the exposed button stream.
Do not alter the controller. Treat the first measured raw clock as an approximate
anchor only for metadata predating the explicit epoch trace.
"""
from engine_run import *
from time_review import Trace,table
import gzip,numpy as np

def ledger(t):
    home=t.recording
    header=read(home/'planmeta.json')
    fields=header['columns'].split()
    must(len(fields)==header['width']==106 and fields[102]=='useGate','controller layout')
    with gzip.open(home/'ledger.bin.gz','rb')as f:
        rows=np.frombuffer(f.read(),'<f4').reshape(-1,header['width'])
    must(len(rows)==t.num and np.all(rows[:,0]==np.arange(t.num)),'ledger length')
    sent=rows[:,fields.index('sent')].astype('i4')
    must(np.array_equal(sent,t('held')),'delivered control')
    flags=rows[:,102]
    must(np.isin(flags,[0.,1.,2.,3.]).all(),'unknown response')
    return flags.astype('i4'),sent

def first(mask):
    s=np.flatnonzero(mask)
    return int(s[0]) if len(s) else None

def single(home,j,previous):
    root=home/('epoch-%03d.tsv'%j)
    t=Trace(home,j);opt=t.spec['options'];cfg=opt['extra'];test=cfg['LAB_CLOCK']=='simulation'
    f,sent=ledger(t)
    raw=t('rawClock')
    if root.exists():
        proof=table(root);origin=float(proof['policyStart']);method='policy_anchor'
    else:origin=raw[0];method='raw_estimate'
    if not test:method='wall_estimate'
    times=(np.float32(origin)+np.arange(t.num,dtype='<f4')/np.float32(60.)) if test else raw.astype('<f4')
    pass_ticks=np.flatnonzero(f==3)
    issued=(sent&2048)!=0
    window=(t('room')==2)
    changed=np.flatnonzero((f==2)|(f==3))
    reject=np.flatnonzero(f==2)
    before=(previous if previous is not None else -60.)
    prior=before;miss=[];near=0
    for i in changed:
        elapsed=np.float32(times[i]-np.float32(prior))
        predicted=2 if elapsed<np.float32(.209)else 3
        if abs(elapsed-.209)<.003:near+=1
        if predicted!=f[i]:miss.append(int(i))
        if f[i]==3:prior=times[i]
    suppressed_before_first=int(np.sum(reject<(pass_ticks[0]if len(pass_ticks)else t.num)))
    return dict(seq=j,frames=t.num,domain=cfg['LAB_CLOCK'],method=method,origin=float(origin),
            previous_pass=previous,first_new_clock_gap=float(times[0]-previous)if previous is not None else None,
            last_new_clock_gap=float(times[-1]-previous)if previous is not None else None,
            flags=Counter(f.tolist()),time_checked=len(changed),predicted_errors=len(miss),near_threshold=near,first_errors=miss[:15],
            first_pass=first(f==3),before_pass_rejects=suppressed_before_first,first_held=first(issued),held=int(issued.sum()),
            first_press=first((t('pressed').astype('i4')&2048)!=0),second_held=int(np.sum(issued&window)),
            gate2_second=int(np.sum((f==2)&window)),gate3_second=int(np.sum((f==3)&window)),
            first_room3=first(t('roomNext')>=3),enemy=first(t('enemy')>0),room=t.latest['room'],reason=t.latest['why'],terminal=t.end['terminal'],
            ledger=sha(t.recording/'ledger.bin.gz')),float(prior)if len(pass_ticks)else previous
def review(out,keys):
    e=envroot('SKUL_EVIDENCE');groups={};sources={}
    for key in keys:
        path=e/'work'/(slug(key)+'.json');sources[key]=sha(path)
        for cmd in read(path)['jobs']:
            folder=e/'实验'/slug(cmd[0]);safe=read(folder/'safety.json');ops=read(folder/'manifest.json')['options']
            must(not safe['faults']and safe['save_unchanged']and safe['no_clients']and safe['original_binaries_unchanged'],'closure')
            must(ops['extra']['LAB_WARM']=='1'and ops['mode']=='auto'and ops['slots']==1,'cohort')
            group=[];previous=None
            for j in range(ops['repeats']):
                data,previous=single(folder/'slot01',j,previous)
                group.append(data)
            groups[cmd[0]]=group
            print(cmd[0],len(group),'use held',[r['held']for r in group][:6],'time rejects',[r['flags'][2]for r in group][:6],
                  'threshold mismatches',sum(r['predicted_errors']for r in group),'stops',sum(r['terminal']=='stop'for r in group))
    save(e/'核验'/(slug(out)+'.json'),dict(source=sha(Path(__file__)),protocols=sources,runs=groups,
        scope='useGate distinguishes no call, frame guard, time guard and allowed use. Other input paths may also emit use. Eligibility check is conditional on passing frame guard.'))
    print('PASS use ledger',sum(len(x)for x in groups.values()))
if __name__=='__main__':review(sys.argv[1],sys.argv[2:])
