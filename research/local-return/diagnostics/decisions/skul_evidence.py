"""Skul-only translation from the frozen 106-field runtime log to evidence windows.

Do not import this adapter in another environment. It defines action tokens,
post-step input sampling, and which exact markers implement a scheduled action.
"""
import os
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
import json,gzip,hashlib
from pathlib import Path
from decision_evidence import VERSION,require,evaluate,summary,target_state
from nn_trace import Ledger,np
from action_lineage import marked
MASKS=('left','right','up','down','jump','dash','basic','skill_1','skill_2','swap','essence','interact','confirm','cancel')
def decode(x):
    if x is None or x<0:return None
    require(int(x)==x and int(x)<1<<len(MASKS),'unknown action bit')
    return [name for k,name in enumerate(MASKS)if int(x)&(1<<k)]
def active(log,t):
    return bool(int(log.get('live')[t])&1)
def from_ledger(path,unit,episode,markers=None):
    stream=Ledger(path)
    marks=marked(path) if markers is None else {int(k):v for k,v in markers.items()}
    q=stream.get;n=len(stream.a)
    get=lambda k,t:int(q(k)[t])
    def clock(t):return float(q('wallMs')[t])
    def number(k,t):
        a=float(q(k)[t]);return a if a>=0 else None
    def scope(t):return 'room-%d'%get('room',t)
    def usable(t,u):
        return u<n and scope(u)==scope(t)and all(active(stream,i)for i in range(t,u+1))
    def credit(t,k,horizon,name,units):
        ok=usable(t,t+horizon)
        return dict(metric=name,unit=units,horizon=horizon,status='observed'if ok else'censored',
                    value=float(q(k)[t+horizon]-q(k)[t]) if ok else None)
    rows=[]
    for t in map(int,np.flatnonzero((q('riskBid')>0)|(q('guardBid')>0))):
        for role,k,source in [('direct','riskBid',1),('guard','guardBid',2)]:
            proposal=get(k,t)
            if proposal<=0:continue
            mask=proposal&(32|512);require(mask in (32,512),'defense identity')
            act='dash'if mask==32 else'swap'
            request=f'{episode}-{role}-{t}'
            route=get('source',t)
            ruling='admit'if route==source else'reject'if get('veto',t)else'unknown'
            seq=[]
            def grants(u):
                return get('action',u)==(1 if mask==32 else 4)or (mask==32 and bool(get('ready',u)&32))
            # The marker pair identifies a one-step steering handoff only.
            # There is no synthetic ticket for decision markers that do not establish this relation.
            enqueue=(mask==32 and marks.get(t)=='steer before dash'and get('clock',t)&32 and
                not get('steer',t)&32 and not get('sent',t)&32 and (get('steer',t)&3)==(get('sent',t)&3))
            release=(enqueue and t+1<n and marks.get(t+1)=='dash after steering' and
                get('sent',t+1)&32 and (get('sent',t+1)&3)==(get('sent',t)&3))
            for i in range(max(t-1,0),min(t+7,n)):
                ack=bool(get('held',i)&mask)if get('sampled',i)&mask else None
                seq.append(dict(tick=i,scope=scope(i),ms=clock(i),live=active(stream,i),read=ack,executing=grants(i),
                    sent=decode(get('sent',i)),queued=request if enqueue and i==t else None,
                    released=request if release and i==t+1 else None))
            # Prices belong to the last quoted bid in a tick. Do not project
            # shared prices back onto a different earlier competing proposal.
            quote_available=not(role=='direct'and get('guardBid',t)>0)
            signals={k0:number(k0,t)for k0 in ('raw','calibrated','short3','short9','short21','exposed9','risk','left','right',
                 'guardExposure','guardThreshold','impact9','threat','urgency','shield','hp','cap','benefit','opportunity')}
            if not quote_available:signals['benefit']=signals['opportunity']=None
            stages=[dict(name=stage,command=decode(get(stage,t)))for stage in ['geometry','trajectory','core','clearance','recovery','guardian','clock','steer','sent']]
            rows.append(dict(schema=VERSION,episode=episode,unit=unit,scope=scope(t),branch=role,request=request,tick=t,token=act,
               response_ticks=5,ruling=ruling,prior_option=decode(get('recovery',t))if role=='guard'else None,
               proposal=decode(proposal),stages=stages,signals=signals,frames=seq,
               effects=[credit(t,'taken',12,'gross_harm','hp'),credit(t,'damage',60,'gross_output','damage')],
               adapter=dict(cell=stream.header['cell'],raw_marker=marks.get(t),ledger=stream.digest,
                  would_veto=bool(get('veto',t))if quote_available and not(role=='guard'and get('riskBid',t)>0)else None,
                  attack_opening=bool(get('opening',t)),tick_rate=60)))
    return rows
def progress_observations(old):
    """Use the existing, isolated re-load audit. Never consumes a native save."""
    opening=json.loads((old/'初始.json').read_bytes())
    before=opening['witch'];rows=[]
    def state(i,values):
        return dict(scope='isolated-sequence-1',revision=i,values={f'upgrade_{k}':n for k,n in enumerate(values)})
    for i in range(1,4):
        p=old/f'step-{i:04d}.json';s=json.loads(p.read_bytes())
        after=s['facts']['witch'];plan=s['budget']['levels']
        require(len(before)==len(after)==len(plan)==12 and s['receipt']['run']==i and s['receipt']['verified'],'longitudinal evidence')
        require(s['record']['witch0']==sum(before) and s['record']['proposed']==sum(plan) and
            s['record']['witch']==sum(after) and s['inputs']['matched']==s['inputs']['probes']>0,'authority')
        rec=dict(episode=i,before=state(i-1,before),target=state(i-1,plan),after=state(i,after),source=hashlib.sha256(p.read_bytes()).hexdigest())
        rec['result']=target_state(rec['before'],rec['target'],rec['after'])
        rows.append(rec);before=after
    return rows
if __name__=='__main__':
    import sys
    rows=from_ledger(Path(sys.argv[1]),'example','run')
    print(json.dumps(summary(evaluate(rows)),indent=2))
