"""Distinguish recommendation, queueing, dispatch, readback and action state.
A causal link here is a controller's own schedule trace, not a causal win attribution.
"""
from nn_trace import Ledger,check,Path,ZipFile,gzip,json,np,Counter
MARKS=('steer before dash','dash after steering','align immunity with delayed contact',
       'protect impact window','protect exposed action','risk dash','risk swap')
def marked(path):
    with ZipFile(path)as source:
        answers={}
        with source.open('states.jsonl.gz')as fp,gzip.GzipFile(fileobj=fp)as log:
            for line in log:
                if b'"policyAction":""'in line or b'"policyAction":null'in line:continue
                row=json.loads(line)
                if row.get('policyAction')in MARKS:answers[row['frame']]=row['policyAction']
    return answers
def identify(role,log,markers):
    q=log.get;rows=[];used=set()
    selected=1 if role=='direct'else 2
    k='riskBid'if selected==1 else'guardBid'
    orders=np.flatnonzero(q(k)>0)
    frames=len(q('frame'))
    def at(name,t):return int(q(name)[t])
    def active(t,u):
        return u<frames and at('room',t)==at('room',u)and all(at('live',i)&1 for i in range(t,u+1))
    for t in map(int,orders):
        desired=at(k,t);action=desired&(32|512);heading=desired&3
        check(action in (32,512),'unexpected action category')
        known=at('source',t)==selected
        now=bool(at('sent',t)&action)
        item=dict(role=role,proposal=t,room=at('room',t),action=action,desired=desired,before=at('recovery',t),
             after_protection=at('guardian',t),after_clock=at('clock',t),after_steering=at('steer',t),issued_now=at('sent',t),
             raw_same_tick=now,accepted=known,conflict_attack=selected==2 and bool(at('recovery',t)&(64|128|256|1024)),
             dispatch=None,kind='veto'if not known else'unknown',key_read=None,transition=None,transition_at=None,damage12=None,output60=None)
        rows.append(item)
        if not known:continue
        # A turning intent is a protocol marker. Mere proximity in time is
        # insufficient to match a later command. A later competing bid
        # does not prove that the older request caused it.
        u=None
        if now and not (t>0 and at('sent',t-1)&action):
            u=t;item['kind']='direct'
        elif action==32 and markers.get(t)=='steer before dash'and active(t,t+1)and \
           markers.get(t+1)=='dash after steering'and (at('clock',t)&32) and not (at('steer',t)&32) and\
           not(at('sent',t)&32) and (at('steer',t)&3)==(at('sent',t)&3)and (at('sent',t+1)&32)and \
           (at('sent',t+1)&3)==(at('sent',t)&3):
            u=t+1;item['kind']='steered'
        elif markers.get(t)=='align immunity with delayed contact':
            item['kind']='clock_pending'
        elif now:item['kind']='already_held'
        elif at('veto',t)>0:item['kind']='veto'
        if u is None:continue
        if u in used:item['kind']='ambiguous';continue
        used.add(u);item['dispatch']=u;item['sent']=at('sent',u)
        if not active(u,u+1)or not (at('sampled',u+1)&action):continue
        item['key_read']=bool(at('held',u+1)&action)
        if not item['key_read']:continue
        motion=4 if action==512 else 1
        def visible(i):return at('action',i)==motion or (action==32 and bool(at('ready',i)&32))
        if not visible(u):
            for h in range(1,6):
                if not active(u,u+h):break
                if visible(u+h):item['transition']=True;item['transition_at']=u+h;break
                if at('sent',u+h)&action and not(at('sent',u+h-1)&action):break
                if h==5:item['transition']=False
        if active(u,u+12):item['damage12']=float(q('taken')[u+12]-q('taken')[u])
        if active(u,u+60):item['output60']=float(q('damage')[u+60]-q('damage')[u])
    states=Counter(z['kind']for z in rows)
    out=dict(n=len(rows),accepted=sum(v['accepted']for v in rows),same=sum(v['raw_same_tick']for v in rows),
        direct=states['direct'],steered=states['steered'],deferred=states['clock_pending'],veto=states['veto'],unresolved=states['unknown']+states['already_held']+states['ambiguous'],
        matched=len(used),observed=sum(v['key_read']is True for v in rows),confirmed=sum(v['transition']is True for v in rows),
        attack_conflict=sum(v['conflict_attack']for v in rows),conflict_confirmed=sum(v['transition']is True and v['conflict_attack']for v in rows))
    check(sum(out[k]for k in ('direct','steered','deferred','veto','unresolved'))==len(rows),'partition')
    check(out['n']>=out['accepted']>=out['matched']>=out['observed']>=out['confirmed'],'action chain')
    return out,rows
def read_one(path,codes=None):
    q=Ledger(path);codes=marked(path)if codes is None else {int(k):v for k,v in codes.items()}
    rows=[];trace={}
    for role in ('direct','guard'):
        top,signals=identify(role,q,codes);rows+=signals;trace[role]=top
    changed=sorted(rows,key=lambda a:a['proposal'])
    return dict(rows=changed,summary=trace,trace=q.digest,marks=codes)
if __name__=='__main__':
    import sys
    print(json.dumps(read_one(Path(sys.argv[1]))['summary'],indent=2))
