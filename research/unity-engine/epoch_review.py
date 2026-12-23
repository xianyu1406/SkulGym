"""A clock may rewind between two valid rollouts. Count actual progress separately from control Hz."""
from engine_run import *
from service_review import service
from time_review import Trace,table
from transition_review import intervals
from delivery_audit import account
import csv,math,numpy as np

def entry_log(file,mode,n,prev):
    with file.open(encoding='utf-8-sig')as stream:
        rows=list(csv.DictReader(stream,delimiter='\t'))
    must(len(rows)==1,'epoch record')
    rec=rows[0]
    must(rec.pop('mode')==mode and int(rec.pop('frames'))==n and int(rec.pop('previous'))==int(prev is not None),'epoch identity')
    q={k:float(v)for k,v in rec.items()}
    must(all(math.isfinite(v)for v in q.values())and q['wallEnd']>=q['wallStart'],'clock data')
    for domain in ['managed','policy','unscaled']:
        start=q[domain+'Start'];end=q[domain+'End'];gap=q[domain+'Gap']
        must(abs((end-start)-n/60)<.0001+end*1.e-7,'elapsed simulation')
        must(abs(start-(prev[domain+'End']if prev else 0.)-gap)<1e-6,'entry inequality')
        if domain=='unscaled':continue
        expected=mode in ('both',domain)
        forecast=prev[domain+'End']-prev['wallEnd']if prev and expected else 0.
        must(abs(forecast-q[domain+'Offset'])<1e-6,'wrong domain')
        if expected:must(gap>=0,'rollback')
    return q

def first(b):
    indexes=np.flatnonzero(b)
    return None if not len(indexes)else int(indexes[0])

def performance(folder):
    s,rows=service(folder);opt=read(folder/'manifest.json')['options'];cfg=opt['extra']
    mode=cfg['LAB_CONTINUITY'];home=folder/'slot01';prev=None;seen=[]
    must(opt['mode']=='auto'and opt['slots']==1 and cfg['LAB_CLOCK']=='simulation'and cfg['LAB_WARM']=='1','test mode')
    for j,r in enumerate(rows):
        t=Trace(home,j);n=t.num
        q=entry_log(home/('epoch-%03d.tsv'%j),mode,n,prev)
        probe=table(home/('domain-%03d.tsv'%j));must(probe['managed']==83 and probe['waitGetter']==2,'clock routes')
        must(abs(q['wallStart']-t('rawClock')[0])<.25,'clock anchor')
        must(r['checks']['proposed_diff']==0 and account(home/('meter-%03d.f64'%j))['complete'],'action')
        bound=intervals(home/('transitions-%03d.tsv'%j),t)
        crossing=first(t('roomNext')>=3)
        enemy=first(t('enemy')>0)
        entered=first(t('roomNext')>=2)
        def elapsed(idx):return None if idx is None else float((t('endstamp')[idx]-t('stamp')[0])/t.frequency)
        wait=0 if entered is None else entered
        last=crossing+1 if crossing is not None else n
        key=t('held').astype('i4')
        actions=(key[wait:last]&2048)!=0
        left=(t('pressed')[wait:last].astype('i4')&2048)!=0
        end=t.latest
        seen.append(dict(run=folder.name,setting=mode,case=s['case'],seq=j,epochs=q,frames=n,
            second=entered,third=crossing,third_wall=elapsed(crossing),first_enemy=enemy,
            seen_enemy_inputs=int(np.count_nonzero(t('enemy')>0)),use_inputs=int(actions.sum()),use_pressed=int(left.sum()),
            pause_inputs=int((t('speed')==0).sum()),wait=bound['delay_s'],logic_s=r['logic_s'],hz=r['rate'],
            terminal=r['terminal'],why=end['why'],last_room=end['room'],chapter=end['chapter'],damage=end['damage'],
            wall=r['episode_s'],reset=r['reset_s'],timer=probe,seed_state_sha=hashlib.sha256(struct.pack('<4i',*[int(t('random'+c)[0])for c in 'ABCD'])).hexdigest(),
            time_series=sha(home/('meter-%03d.f64'%j)),receipt=sha(home/('epoch-%03d.tsv'%j))))
        prev=q
    return s,seen

def analyze(protocol,out):
    e=envroot('SKUL_EVIDENCE');path=e/'work'/(slug(protocol)+'.json');plan=read(path)
    groups={};collected=[];modes=Counter()
    for cmd in plan['jobs']:
        run=e/'实验'/slug(cmd[0])
        s,q=performance(run)
        modes[q[0]['setting']]+=1
        groups[cmd[0]]=q;collected.append(s)
        print(cmd[0],s['case'],q[0]['setting'],'frames',[w['frames']for w in q][:10],
           'room3',[w['third']for w in q][:10],'enemy',[w['first_enemy']for w in q][:10],
           'clock gaps',[(round(w['epochs']['managedGap'],2),round(w['epochs']['policyGap'],2))for w in q[1:4]])
    root=e/'核验'/slug(out);root.mkdir()
    save(root/'clock.json',dict(episodes=groups,study=sha(path),audit=sha(Path(__file__)),settings=modes,
         note='Each process is a unit. First reaching the third room and first enemy contact are distinct. Censor at the true observed length, not the planned budget.'))
    save(root/'services.json',collected)
    print('PASS clock accounting',len(collected),sum(t['controlled_inputs']for t in collected))
if __name__=='__main__':analyze(*sys.argv[1:3])
