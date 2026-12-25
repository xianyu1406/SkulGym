"""Verify every live client and episode, including an end-to-end exposure denominator."""
from engine_run import *
from service_review import service
from time_review import Trace
from key_review import analyze
from decision_pass import prepare
from async_wait_review import decode
from use_review import single
from unscaled_review import check_key,clocks
from collections import Counter,defaultdict
import numpy as np

def sidecar(t,j,meta,required):
    path=t.slot/('pending-%03d.bin'%j)
    scans,steps=decode(path.read_bytes(),t.num,t.frequency,len(meta['sequence']),required)
    active=Counter();blocked=Counter()
    for i,events in scans.items():
        site=meta['sequence'][i]['owner'].split('+')[0]
        active[site]+=len(events);blocked[site]+=sum(1-q[1]for q in events)
    return dict(observers=active,polls_false=blocked,records=len(steps),
        additional=sum(bool(x['paced']and not x['covered'])for x in steps),
        extra_s=sum(x['seconds']for x in steps if x['paced']and not x['covered']),proof=sha(path))
def observation(home,slots,repeats,meta,required):
    rows=[];failures=[];stats=Counter();scans=Counter();false=Counter()
    for no in range(1,slots+1):
        slot=home/('slot%02d'%no);previous=None;prior=None;lastpress={}
        for j in range(repeats):
            t=Trace(slot,j);ex=prepare(slot,j)
            controls=analyze(t,previous);previous=controls['epoch']
            use,prior=single(slot,j,prior)
            polls=sidecar(t,j,meta,required)
            must(polls['extra_s']<=controls['wait_s']+.0001,'delay greater than accounted pacing')
            bad=Counter();first=Counter()
            mask=t('pressed').astype('i4');twice=t('inputDouble').astype('i4')
            now=clocks(previous['unscaledStart'],t.num)
            bad['double_without_press']=int(np.count_nonzero(twice&~mask))
            for k in range(18):
                at=np.flatnonzero(mask&(1<<k))
                if not len(at):continue
                z=check_key(now[at],(twice[at]&(1<<k))>0,lastpress.get(k))
                if z['cross']is not None:
                    first['observed']+=1;first['double']+=int(z['first_flag'])
                    bad['cross']+=int(z['cross_error']or z['cross']<0)
                lastpress[k]=now[at[-1]]
                bad['within']+=int(z['within_errors'])
            bad.update(unexplained=controls['unresolved'],threshold=use['predicted_errors'],lost_status=int(controls['why']=='no progress'))
            bad.update({'alignment_'+k:v for k,v in ex['alignment'].items()})
            bad.update({'reported_'+k:v for k,v in ex['issues'].items()})
            if any(bad.values()):failures.append(dict(slot=no,epoch=j,issues={k:v for k,v in bad.items()if v}))
            scans.update(polls['observers']);false.update(polls['polls_false'])
            stats.update(n=t.num,elapsed=t.end['wall'],episodes=1,additional=polls['additional'],poll_s=polls['extra_s'],
                all_pacing=controls['wait_s'],raw_edges=controls['raw_discrepancies'],unresolved=controls['unresolved'],
                cross_key_observed=first['observed'],cross_double=first['double'],ready_combat=ex['live']['fighting']['n'])
            rows.append(dict(slot=no,index=j,actual=t.num,terminal=t.end['terminal'],wall=t.end['wall'],first_room3=use['first_room3'],
                room=t.latest['room'],chapter=t.latest['chapter'],skull=t.latest['skull'],hp=t.latest['hp'],additional=polls,
                clocks=previous,cross_keys=first,checks=bad,exposure=ex['live'],raw_edges=controls['raw_discrepancies'],
                journal=ex['ledger'],readback=controls['identity']))
    return dict(rows=rows,counts=stats,scans=scans,false=false,failures=failures)
def report(protocol,out):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    source=e/'work'/(slug(protocol)+'.json');spec=read(source)
    groups={};issues=[];amount=0
    for cmd in spec['jobs']:
        key=slug(cmd[0]);folder=e/'实验'/key
        opt=read(folder/'manifest.json')['options'];s,records=service(folder)
        build=slug(opt['build']);metadata=read(d/'builds'/build/'calls.json')
        must(all(b==metadata['library']==spec['versions'][build]for b in s['programs']),'program identity')
        must(s['mode']=='auto'and s['controlled_inputs']==s['callback_count'],'closed loop')
        must(not any(n for k,n in s['sentinels'].items()if k.endswith('faults')),'support')
        x=observation(folder,s['slots'],opt['repeats'],metadata,opt['extra']['LAB_REQUEST_PACE']=='pace')
        data=x['counts'];must(data['n']==s['controlled_inputs'],'episode accounting')
        data['aggregate_combat_hz']=data['ready_combat']/s['wall_active']
        data['aggregate_input_hz']=s['effective_active_hz']
        data['pressure_samples']=s['resources']['pressure']
        data['aggregate_combat_cold_hz']=data['ready_combat']/s['wall_inclusive']
        amount+=data['n'];groups[key]=x
        if data['pressure_samples']or x['failures']:issues.append(key)
        print(key,data['n'],round(data['aggregate_input_hz'],2),round(data['aggregate_combat_hz'],2),
             round(data['poll_s'],3),data['raw_edges'],data['unresolved'],data['pressure_samples'],len(x['failures']))
    save(e/'核验'/(slug(out)+'.json'),dict(groups=groups,quarantine=issues,controls=amount,code=sha(Path(__file__)),registration=sha(source),
       note='Inputs and ready combat observations use the full duration from the first active client to final step with reset gaps. Per-client active time and the sum of all extra waits can overlap.'))
    print('AUDITED demand scheduling',amount,'issues',issues)
    if issues:raise SystemExit(2)
if __name__=='__main__':report(*sys.argv[1:3])
