"""Native input clearing is observable. Keep the adjacent-mask and engine-aware
tests separate. Never synthesize key presses or modify an action stream.
"""
from engine_run import *
from time_review import Trace
from service_review import service
from delivery_audit import key_edges,account
from epoch_review import entry_log
from transition_review import intervals
import numpy as np

ALL=(1<<18)-1
def compare(held,down,up,prior,cleared,observed,last):
    previous=np.empty_like(held);previous[0]=prior;previous[1:]=held[:-1]
    expected_down,expected_up=key_edges(held,prior)
    with_reset=(previous&~cleared)|(held&cleared)
    return dict(raw_pressed=down!=expected_down,raw_released=up!=expected_up,
        prior_before_clear=observed!=(previous&~cleared),native_last=last!=with_reset,
        pressed=down!=(expected_down&~cleared),released=up!=(expected_up&~cleared),
        interpreted_pressed=down!=(held&~last),interpreted_released=up!=(last&~held))

def analyze(t,prev=None):
    def a(k):return t(k).astype('i8')
    opt=t.spec['options']['extra']
    idx=t.folder.name[1:]
    origin=read(t.folder/'entry.json')
    mode=opt['LAB_CONTINUITY']
    clock=entry_log(t.slot/('epoch-'+idx+'.tsv'),mode,t.num,prev)
    keep=opt.get('LAB_UNSCALED_CARRY')=='1'
    expected=prev['unscaledEnd']-prev['baseUnscaledEnd']if keep and prev else 0.
    must(abs(clock['unscaledOffset']-expected)<.0001 and (not keep or not prev or clock['unscaledGap']>=0),'unscaled origin')
    observed=account(t.slot/('meter-'+idx+'.f64'))
    must(observed['n']==t.num and not (set(observed['errors'])-{'pressed','released'}),'unrelated delivery failure')
    must(not t.facts()['checks']['proposed_diff'],'live control')
    mask=a('held');cleared=a('inputClear')
    down=a('pressed');up=a('released')
    before=a('inputBefore');last=a('inputLast')
    proof=compare(mask,down,up,int(origin['held']),cleared,before,last)
    proof.update(incomplete=a('inputSeen')!=ALL,overlap=a('inputDuplicate')!=0,
        disabled=a('inputEnabled')!=ALL,misplaced=a('inputTime')!=a('unity'))
    raw=proof['raw_pressed']|proof['raw_released']
    pending=np.zeros(t.num,dtype=bool)
    counts={}
    for k,fail in proof.items():
        counts[k]=int(np.count_nonzero(fail))
        if not k.startswith('raw_'):pending|=fail
    for k in ['pressed','released']:
        must(observed['errors'].get(k,0)==counts['raw_'+k],'ledger mismatch')
    clears=a('clearCalls');dialogs=a('dialogueCloses')
    must(np.all(np.diff(clears)>=0)and np.all(np.diff(dialogs)>=0),'cumulative input calls')
    entries=np.flatnonzero(pending|raw|(cleared!=0))
    rows=[]
    for i in entries:
        base=max(0,i-2)
        def delta(v):return int(v[i]-v[base])
        rows.append(dict(index=int(i),room=int(t('room')[i]),raw_discrepancy=bool(raw[i]),unresolved=bool(pending[i]),
                   previous=int(mask[i-1])if i else origin.get('held',0),mask=int(mask[i]),native_prior=int(last[i]),
                   before=int(before[i]),clear=int(cleared[i]),down=int(down[i]),up=int(up[i]),
                   clear_calls_in_window=delta(clears),dialogue_closes_in_window=delta(dialogs),
                   checks=[name for name,value in proof.items() if value[i]]))
    transition=intervals(t.slot/('transitions-'+idx+'.tsv'),t)
    return dict(identity=sha(t.slot/('meter-'+idx+'.f64')),epoch=clock,unscaled_carried=keep,n=t.num,
         terminal=t.end['terminal'],room=t.latest['room'],chapter=t.latest['chapter'],why=t.latest['why'],
         pressed_double=int(np.count_nonzero(a('inputDouble'))),repeat=int(np.count_nonzero(a('inputRepeat'))),
         wait_s=transition['delay_s'],checks=counts,raw_discrepancies=int(raw.sum()),unresolved=int(pending.sum()),
         cleared_ticks=int(np.count_nonzero(cleared)),window=rows,original=observed)

def audit(protocol,out):
    e=envroot('SKUL_EVIDENCE');path=e/'work'/(slug(protocol)+'.json');spec=read(path)
    data={};counts=Counter();stats=[]
    for cmd in spec['jobs']:
        name=slug(cmd[0]);d=e/'实验'/name;h=d/'slot01'
        service_summary,episodes=service(d);stats.append(service_summary)
        must(service_summary['slots']==1 and service_summary['callback_count']==service_summary['controlled_inputs'],'callback')
        must(not service_summary['sentinels']['query_faults'],'query')
        prev=None;items=[]
        for j in range(len(episodes)):
            z=analyze(Trace(h,j),prev);items.append(z);prev=z['epoch']
            for k in ['n','raw_discrepancies','unresolved','cleared_ticks']:counts[k]+=z[k]
            counts['epochs']+=1
            counts['no_progress']+=int(z['why']=='no progress')
            for r in z['window']:
                if not r['raw_discrepancy']:continue
                counts['near_clear']+=int(r['clear_calls_in_window']>0)
                counts['near_dialogue']+=int(r['dialogue_closes_in_window']>0)
                counts['clear_flag']+=int(r['clear']>0)
        data[name]=items
        print(name,'frames',[v['n']for v in items][:8],'terminal',dict(Counter(v['terminal']for v in items)),
                'raw',sum(t['raw_discrepancies']for t in items),'unresolved',sum(t['unresolved']for t in items))
    folder=e/'核验'/slug(out);folder.mkdir()
    save(folder/'keys.json',dict(source=sha(Path(__file__)),design=sha(path),cases=data,summary=counts,approved_for_training=False,
          scope='Count a native clear only if the live flag was read before commit. Clear-call and dialogue counters describe proximity only. Preserve the adjacent-mask outcome.'))
    save(folder/'services.json',stats)
    print('ACCOUNTED',dict(counts))
    must(not counts['unresolved'],'unresolved native delivery')
if __name__=='__main__':audit(*sys.argv[1:3])
