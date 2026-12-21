"""Causal ordering on frame-indexed decision evidence. A future overlap is a proxy,
not a causal statement about what a different input would have accomplished.
The same functions read developer fixtures, private sessions and sealed ZIPs.
"""
from pathlib import Path
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):os.environ[key]='1'
import gzip,io,json,csv,hashlib,sys,math,time,struct
from collections import Counter
from zipfile import ZipFile
from statistics import mean
import numpy as np
HEADS=['Risk','Forecast','Guard','Impact','Transit']
CELLS={'base':31,'no-neural':0,'classical':0,'risk-out':30,'forecast-out':29,
       'guard-out':27,'impact-out':23,'transit-out':15,'weights':31,'gate':31,'joint':31}
def check(x,s):
    if not x:raise ValueError(s)
def count(a):return int(np.count_nonzero(a))
def rate(a,b):return float(a/b)if b else None
def describe(x):
    return dict(n=len(x),sum=float(x.sum(dtype='f8')),median=float(np.median(x)) if len(x)else None,
        p95=float(np.quantile(x,.95))if len(x)else None)
def lag(x,n=1,pad=0):
    value=np.empty_like(x)
    if n>0:value[:n]=pad;value[n:]=x[:-n]
    elif n<0:value[n:]=pad;value[:n]=x[-n:]
    else:value[:]=x
    return value
def starts(x):return x&~lag(x)
def flags(x,k):return (x.astype('i4')&k)!=0
def score(p,y):
    if not len(p):return dict(n=0,positive=0,probability_sum=0.,brier_sum=0.,nll_sum=0.)
    q=np.clip(p.astype('f8'),1e-7,1-1e-7)
    return dict(n=len(p),positive=int(y.sum()),probability_sum=float(q.sum()),
          brier_sum=float(((p.astype('f8')-y)**2).sum()),nll_sum=float(-np.log(np.where(y,q,1-q)).sum()))
class Ledger:
    def __init__(self,folder,cell=None,receipt=None):
        folder=Path(folder)
        if folder.is_dir():
            blobs={k:(folder/k).read_bytes()for k in ('planmeta.json','ledger.bin.gz','actions.bin','latency.json','latest.json')}
        else:
            with ZipFile(folder)as z:
                blobs={k:z.read(k)for k in ('planmeta.json','ledger.bin.gz','actions.bin','latency.json','latest.json')}
                if receipt is None:receipt=json.loads(z.read('receipt.json'))
        header=json.loads(blobs['planmeta.json']);times=json.loads(blobs['latency.json']);end=json.loads(blobs['latest.json'])
        self.header=header;self.times=times;self.end=end
        self.digest=hashlib.sha256(blobs['ledger.bin.gz']).hexdigest()
        self.tape=hashlib.sha256(blobs['actions.bin']).hexdigest()
        check(header['cell']in CELLS and (cell is None or header['cell']==cell) and header['mask']==CELLS[header['cell']],'cell')
        check(header['format']==1 and header['frequency']>0,'format')
        cols=header['columns'].split()
        check(header['width']==len(set(cols))==len(cols)==106,'trace dimensions')
        a=np.frombuffer(gzip.decompress(blobs['ledger.bin.gz']),dtype='<f4').reshape(-1,len(cols))
        check(len(a)>0 and np.isfinite(a).all(),'nonfinite trace')
        self.a=a;self.col={k:i for i,k in enumerate(cols)}
        c=self.get;n=len(a)
        check(n==times['frames']==end['frame']==end['runTelemetry'][0],'length')
        check(np.array_equal(c('frame'),np.arange(n,dtype='i4')),'nonconsecutive')
        check(np.array_equal(c('sent'),np.frombuffer(blobs['actions.bin'],dtype='<i4')),'action divergence')
        check((np.diff(c('room'))>=0).all()and(np.diff(c('wallMs'))>=0).all(),'time or room reversal')
        if receipt is not None:
            check(self.tape==receipt['tape'] and n==receipt['inputs'],'receipt')
        check(len(times['calls'])==len(times['ticks'])==len(HEADS),'head count')
        for j,k in enumerate(HEADS):
            counts=c('n'+k)
            check(counts.sum(dtype='f8')==times['calls'][j] and np.min(counts)>=0,'number of calls '+k)
            check((header['mask']&(1<<j))or times['calls'][j]==0,'disabled role contributed')
            check(np.all(c('us'+k)[counts==0]==0),'latency without evaluation')
            check(abs(c('us'+k).sum(dtype='f8')-times['ticks'][j]*1e6/header['frequency'])<max(.25,.00001*c('us'+k).sum(dtype='f8')),'latency totals '+k)
        calls=times['calls'];check([calls[0],sum(calls[1:4]),calls[4]]==end['runTelemetry'][1:4],'role total')
        check(count((c('defensive')>0)&flags(c('sent'),32))==end['runTelemetry'][6],'dash accounting')
        check(not np.any((c('short9')>=0)&(c('nForecast')==0)),'missing forecast')
        if header['mask']&2==0:check((c('short9')<0).all(),'inactive short head')
        if header['mask']&4==0:check((c('guardBid')<0).all(),'inactive guard')
        if header['mask']&8==0:check((c('impactPick')<0).all(),'inactive timing')
        if header['mask']&16==0:check((c('routeFrom')<0).all(),'inactive transition')
    def get(self,key):return self.a[:,self.col[key]]
    def report(self,events=None):
        c=self.get;n=len(self.a);frames=c('frame');room=c('room');live=flags(c('live'),1)
        combat=live&flags(c('live'),2);exposed=live&~flags(c('ready'),96)
        keys=c('sent').astype('i4');held=c('held').astype('i4');sample=c('sampled').astype('i4')
        recorded=(sample>0)&(frames>0);previous=lag(keys)
        exact=recorded&(held==previous)
        row=dict(version=1,frames=n,ledger=self.digest,tape=self.tape,mode=self.header['cell'],enabled=self.header['mask'],
            active=count(live),combat=count(combat),press_samples=count(recorded),press_match=count(exact),
            press_bit_mismatch=count(recorded&(((held^previous)&sample)!=0)),policy_us=describe(c('usPolicy')[live]),
            engine_clock_diff=int(c('scriptFrame')[-1]-c('scriptFrame')[0]-(n-1)),
            wall_clock_s=float(c('wallMs')[-1]/1000))
        row['layers']={k:dict(calls=self.times['calls'][i],ticks=self.times['ticks'][i],
               microseconds=self.times['ticks'][i]*1e6/self.header['frequency'],
               per_call_median_frame_mean=describe(c('us'+k)[c('n'+k)>0]/c('n'+k)[c('n'+k)>0])['median'])
               for i,k in enumerate(HEADS)}
        row['use']=dict(by_frame=count(c('useGate')==1),by_wall=count(c('useGate')==2),accepted=count(c('useGate')==3))
        row['casting']=dict(ready=count(exposed&flags(c('ready'),1)),cover=count(live&flags(c('ready'),96)))
        stop=np.cumsum(~live)
        def can_follow(ix,horizon):
            k=np.minimum(ix+horizon,n-1)
            return (ix+horizon<n)&(room[ix]==room[k])&live[ix]&(stop[k]==stop[ix])
        def future(ix,k):
            if not len(ix):return np.empty((0,k),dtype='i4')
            return np.minimum(n-1,ix[:,None]+np.arange(1,k+1,dtype='i4'))
        def result(ix,k):
            valid=can_follow(ix,k)
            z=ix[valid];prior=c('taken');output=c('damage')
            return dict(known=len(z),censored=len(ix)-len(z),hurt=count(prior[z+k]>prior[z]+.25),
                 gross=float(np.maximum(0,prior[z+k]-prior[z]).sum(dtype='f8')),
                 dealt=float(np.maximum(0,output[z+k]-output[z]).sum(dtype='f8')))
        def delay(data):
            t=np.flatnonzero(data);return int(t[0])if len(t)else None
        def test(ix):
            return ix[can_follow(ix,5)]
        # A ready, exposed onset is an opportunity to execute a defensive command.
        # A standing input held across frames is counted once. The defensive
        # label is the original controller's own, not a post-hoc action name.
        dash=flags(keys,32);request=starts(dash)&(c('defensive')>0)&exposed
        ix=np.flatnonzero(request);t=test(ix);window=future(t,5)
        pulled=((sample[t+1]&32)>0)&((held[t+1]&32)>0)
        confirms=(((c('action')[window]==1)|flags(c('ready')[window],32))).any(axis=1)
        following=lag(np.where(starts(dash),frames,n),-1,pad=n)
        next_start=np.minimum.accumulate(following[::-1])[::-1]
        fast_repeat=next_start[t]-t<=5
        # Require an exposed onset, matching next input and a 5-frame observed
        # entry into dash/evasion without a competing fresh dash.
        usable=pulled&~fast_repeat
        yes=t[usable&confirms];z=yes[can_follow(yes,12)&(next_start[yes]-yes>12)]
        future12=future(z,12)
        yes_contact=((c('stationary')[future12]>0)|(c('coast')[future12]>0)).any(axis=1)
        missing=(c('unmeasured')[future12]>0).any(axis=1)
        actual=(c('actualBody')[future12]>0).any(axis=1)
        injured=c('taken')[z+12]>c('taken')[z]+.25
        classified=yes_contact|~missing
        row['dash']=dict(stamp_without_key=count((c('defensive')>0)&~dash),eligible=len(ix),observed=len(t),confirmed_key=count(pulled),assessable=count(usable),
             executed=len(yes),unexecuted=count(usable&~confirms),ambiguous=count(fast_repeat),
             followed=len(z),covered=count(yes_contact),protected=count(yes_contact&~injured),
             paid=count(yes_contact&injured),no_visible_need=count(~yes_contact&~missing&~injured),
             no_signal_hurt=count(~yes_contact&~missing&injured),unclassified=count(~classified),actual_overlap=count(actual),
             actual_no_harm=count(actual&~injured),after12=result(yes,12),after24=result(yes,24))
        check(sum(row['dash'][k]for k in ('protected','paid','no_visible_need','no_signal_hurt','unclassified'))==len(z),'coverage partition')
        # Merge consecutive identical opportunities and avoid treating each
        # frame of an attack animation as another missed decision.
        action=(keys&(64|128|256|1024))!=0
        op=live&(c('opening')>0)
        indices=np.flatnonzero(op)
        keep=[]
        if len(indices):
            focus=c('targetId');last=-100;before=-1;prior_room=-1
            for u in indices:
                if room[u]!=prior_room or focus[u]!=before or u-last>6:keep.append(int(u))
                last=int(u);before=focus[u];prior_room=room[u]
        eligible=np.asarray(keep,dtype='i4');active=eligible[can_follow(eligible,6)]
        within=np.minimum(active[:,None]+np.arange(0,6),n-1)
        tried=action[within].any(axis=1)
        motion=((c('action')[within+1]==2)|(c('action')[within+1]==3)).any(axis=1)
        before=flags(c('core'),64|128|256|1024)
        row['attack']=dict(frames=count(op),emitted=count(op&action),windows=len(eligible),visible=len(active),attempted=count(tried),
            attack_or_skill=count(tried&motion),no_attempt=count(~tried),displaced=count(op&before&~action),
            substituted_defense=count(op&before&~action&dash),after24=result(active[tried],24),no_attack24=result(active[~tried],24))
        # Direct neural rerouting, incremental protection and delay are distinct.
        # A disagreement alone is neither a prevented hit nor a causal benefit.
        path=c('routeFrom')>=0;changed=path&(c('routeAlt')!=c('routeChosen'))
        guard=c('guardBid')>0;early=c('riskBid')>0;delay_set=c('guardian')!=c('clock')
        geometric=c('trajectory')>=0
        row['chain']=dict(
            decision_frames=count(live),risk_frames=count(c('raw')>=0),forecast_frames=count(c('short9')>=0),
            guard_evaluated=count(c('guardBid')>=0),direct_bid=count(early),guard_bid=count(guard),
            direct_committed=count(c('source')==1),guard_committed=count(c('source')==2),
            would_veto=count(c('veto')>0),actual_veto=count((c('veto')>0)&(c('source')==0)),
            geometry_move=count(geometric),risk_opened_motion=count(geometric&(c('geometry')<0)),
            timing_evaluated=count(c('impactPick')>=0),timing_changes=count(delay_set),steering_changes=count(c('clock')!=c('steer')),
            post_filter_changes=count(c('steer')!=c('sent')),graph_comparisons=count(path),first_hop_changes=count(changed),
            guard_over_attack=count(guard&flags(c('recovery'),64|128|256|1024)),
            guard_over_movement=count(guard&flags(c('recovery'),3)),prior_to_guard=count(c('clearance')!=c('recovery')),
            opportunities_changed=count((early|guard)&op),committed_active=count(((c('source')>0)|delay_set)&live))
        for label,mask0 in [('direct',early),('guard',guard),('clock',delay_set),('veto',c('veto')>0)]:
            pos=np.flatnonzero(mask0)
            want=np.where(early[pos],c('riskBid')[pos],c('guardBid')[pos]).astype('i4')&(32|512)
            if label=='clock':want=c('clock')[pos].astype('i4')&(32|512)
            same=(want>0)&((keys[pos]&want)==want)
            obs=pos[same&can_follow(pos,5)]
            ok=want[same&can_follow(pos,5)]
            arrived=((held[obs+1]&ok)==ok)&((sample[obs+1]&ok)==ok)
            ahead=future(obs,5)
            semantic=np.where(ok==32,((c('action')[ahead]==1)|flags(c('ready')[ahead],32)).any(axis=1),(c('action')[ahead]==4).any(axis=1))
            row[label]=dict(n=len(pos),one_tick_match=count(same),evaluable=len(obs),read=count(arrived),responded=count(arrived&semantic),
               after12=result(pos,12),after60=result(pos,60))
        pred=np.flatnonzero((c('short9')>=0)&exposed)
        p=pred[can_follow(pred,9)]
        prev=c('taken');y=prev[p+9]>prev[p]+.25
        at=c('short9')[p]
        row['forecast']=dict(n=len(pred),uncertain=len(pred)-len(p),all=score(at,y),boundary=score(at[(at>=.06)&(at<=.21)],y[(at>=.06)&(at<=.21)]),
                        actionable=score(at[flags(c('ready')[p],1)],y[flags(c('ready')[p],1)]))
        row['first_network']=delay((c('nRisk')+c('nGuard')+c('nForecast')+c('nTransit')+c('nImpact'))>0)
        row['first_intervention']=delay((c('source')>0)|delay_set|changed)
        if events is not None:
            interesting=np.flatnonzero(early|guard|delay_set|changed|request)
            for i in interesting:
                v={key:int(c(key)[i])for key in ['frame','room','ready','core','clearance','recovery','guardian','clock','steer','sent','source','veto','routeFrom','routeTo','routeAlt','routeChosen']}
                v.update({k:round(float(c(k)[i]),6)for k in ['raw','calibrated','short9','risk','guardExposure','guardThreshold','impact9','geometry','trajectory','riskBid','guardBid','benefit','opportunity']})
                v.update(prior_key=int(previous[i]),readback=int(held[i+1])if i+1<n and sample[i+1]>0 else None,
                         dispatched=bool(request[i]),after12=None,damage60=None,output60=None,action5=None)
                if i+5<n and room[i+5]==room[i]and stop[i+5]==stop[i]:
                    v['action5']=[int(g)for g in c('action')[i+1:i+6]]
                if i+12<n and room[i+12]==room[i]and stop[i+12]==stop[i]:
                    v['after12']=round(float(c('taken')[i+12]-c('taken')[i]),3)
                if i+60<n and room[i+60]==room[i]and stop[i+60]==stop[i]:
                    v.update(damage60=round(float(c('taken')[i+60]-c('taken')[i]),3),output60=round(float(c('damage')[i+60]-c('damage')[i]),3))
                events.append(v)
        return row
if __name__=='__main__':
    if len(sys.argv)<2:raise SystemExit('python -B nn_trace.py PATH [CELL] [EVENTS.csv]')
    entries=[]if len(sys.argv)>3 else None
    log=Ledger(sys.argv[1],None if len(sys.argv)==2 else sys.argv[2])
    q=log.report(entries)
    print(json.dumps(q,sort_keys=True,indent=2,allow_nan=False))
    if entries:
        with Path(sys.argv[3]).open('x',encoding='utf-8-sig',newline='')as stream:
            f=csv.DictWriter(stream,fieldnames=entries[0].keys());f.writeheader();f.writerows(entries)

