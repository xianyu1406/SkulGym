"""Inspect full, already closed Unity logs and episode boundaries without filtering failures.
The sequence alignment requires the expected number of monotonically ordered castle loads.
"""
from engine_run import *
from collections import Counter,defaultdict
import re,numpy as np
from time_review import Trace

EXC=re.compile(r'^(?P<code>(?:[A-Za-z0-9_.]+)?Exception)(?::|$)')
ENTRY=re.compile(r'^\[Load Stage\]\s+(?:Hardmode)?Castle,')
def stack(lines,i):
    codes=[]
    for s in lines[i+1:i+30]:
        if not s.startswith('  at '):break
        method=s[5:].split(' [0x')[0].replace('(wrapper dynamic-method) ','').replace('(wrapper managed-to-native) ','')
        k=method.split('(')[0].strip()
        if '.DMD<'in k:k=k.split('.DMD<')[0]+'.MoveNext'
        if k:codes.append(k[:150])
    return codes
def scan(lines):
    starts=[];data=[];phase=-1
    for i,s in enumerate(lines):
        if ENTRY.match(s):
            starts.append(i+1);phase+=1
        m=EXC.match(s)
        if not m:continue
        frames=stack(lines,i)
        important=next((name for name in frames if not name.startswith(('UnityEngine.','System.','Mono.'))),frames[0]if frames else 'unknown')
        data.append(dict(kind=m.group('code'),stage=phase,line=i+1,owner=important,top=frames[:4]))
    return starts,data

def longest(mask):
    difference=np.diff(np.r_[False,mask,False].astype('i4'))
    begin=np.flatnonzero(difference==1);end=np.flatnonzero(difference==-1)
    if len(begin)==0:return dict(start=None,length=0,tail=0)
    j=np.argmax(end-begin)
    return dict(start=int(begin[j]),length=int(end[j]-begin[j]),tail=int(end[-1]-begin[-1])if end[-1]==len(mask)else 0)

def endpoints(home,j,read_signals=True):
    d=home/('e%03d'%j);entry=read(d/'entry.json');end=read(d/'latest.json');r=read(d/'result.json')
    record={k:end.get(k)for k in ('frame','room','map','chapter','hp','blocked','dialogue','dialogueName','why','enemyCount','stop','outcome')}
    record.update(seq=j,terminal=r['terminal'],elapsed=r['wall'],reset_s=r['reset'],
                  at_start={k:entry.get(k)for k in ('chapter','room','map','blocked','dialogue','dialogueName','hp')})
    if read_signals:
        t=Trace(home,j)
        if {'blockedPrompt','dialoguePrompt','hasMap'}<=set(t.columns):
            blocked=t('blockedPrompt')==1
            dialog=t('dialoguePrompt')==1
            eligible=blocked&~dialog&(t('hasMap')==1)&(t('speed')>0)
            record.update(blocked_intervals=longest(blocked),blocked_no_visible_dialogue=longest(eligible),dialogue_intervals=longest(dialog),
                attempted_while_blocked=int(np.sum(eligible&(t('held')!=0))),unavailable_no_dialogue=int(eligible.sum()))
    return record
def lane(home,n,read_signals=True):
    f=home/'player.log'
    lines=f.read_text(encoding='utf-8-sig',errors='replace').splitlines()
    starts,events=scan(lines);qualified=len(starts)==n
    records=[endpoints(home,i,read_signals)for i in range(n)]
    for rec in records:
        selected=[e for e in events if e['stage']==rec['seq']]if qualified else []
        rec['observed_issues']=Counter(x['kind']+'/'+x['owner']for x in selected)if qualified else None
        rec['typing_fault']=any('NpcConversationBody' in e['owner'] and e['kind'].endswith('IndexOutOfRangeException')for e in selected)if qualified else None
    signals=Counter()
    for row in records:
        signals['outcomes_'+row['terminal']]+=1
        signals['stalled']+=int(row['why']=='no progress')
        signals['signals']+=row['frame']
        signals['open_dialogue_end']+=int(bool(row['dialogue']))
        if qualified:
            signals['type_fault']+=int(row['typing_fault'])
            signals['both']+=int(row['typing_fault']and row['why']=='no progress')
    return dict(episodes=records,metrics=signals,starts=starts,attributed=qualified,events=events,version=sha(f),
       types=Counter(v['kind']+'/'+v['owner']for v in events))

def collect(protocols,output):
    root=envroot('SKUL_EVIDENCE');all0=Counter();data={};source={}
    for key in protocols:
        p=root/'work'/(slug(key)+'.json');source[key]=sha(p);meta=read(p)
        for job in meta['jobs']:
            label=job[0];d=root/'实验'/slug(label);opt=read(d/'manifest.json')['options']
            guard=read(d/'safety.json')
            must(guard['no_clients']and guard['original_binaries_unchanged']and guard['save_unchanged']and not guard['faults'],'open or interrupted')
            must(opt['mode']=='auto','autonomous only')
            for slot in range(1,opt['slots']+1):
                token=label+'/slot%02d'%slot
                must(token not in data,'duplicate')
                q=lane(d/('slot%02d'%slot),opt['repeats'])
                data[token]=q;all0.update(q['metrics'])
                print(token,q['attributed'],dict(q['metrics']),q['types'].most_common(2))
    save(root/'核验'/(slug(output)+'.json'),dict(cases=data,totals=all0,program=sha(Path(__file__)),source=source,
         scope='A logged exception is not proof of process failure or loss of input. A completed process is not proof that gameplay continued. Retain pre-load and non-attributable events.'))
    print('CHECKED',len(data),'logs',dict(all0))
if __name__=='__main__':collect(sys.argv[2:],sys.argv[1])
