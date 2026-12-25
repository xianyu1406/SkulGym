"""Audit the original iterator's completion bits and the following update's optional pacing.
Requests are grouped by call site, never assumed to be the same instance.
"""
from engine_run import *
from time_review import Trace,table,paired,tapetest
from transition_review import intervals
from key_review import compare,ALL
from delivery_audit import account
from contact_review import proof
from service_review import service
from cadence_panel import options
from collections import Counter,defaultdict
import numpy as np,statistics,struct,itertools

HEADER=struct.Struct('<iiqi')
ROW=struct.Struct('<iiiiqq')

def decode(data,n,frequency,sites,enabled):
    revision,num,hz,active=HEADER.unpack_from(data)
    must((revision,num,hz,active)==(1,sites,frequency,int(enabled))and 1<=sites<=62,'poll version')
    payload=memoryview(data)[HEADER.size:]
    must(len(payload)%ROW.size==0,'truncated wait receipts')
    bits=defaultdict(int);seen=set();reads=defaultdict(list);delays=[];prev=-1;earliest=-1
    for i,site,ok,paced,wall,mask in ROW.iter_unpack(payload):
        must(0<=i<n and i>=prev and ok in (0,1)and wall>=0,'poll order')
        prev=i
        if site==-1:
            must(i>0 and mask>0 and mask==bits[i-1] and i not in seen,'missing observation or repeated charge')
            seen.add(i);must(paced==int(enabled),'mode drift')
            if not paced and not ok:must(wall==0,'unscheduled delay')
            delays.append(dict(tick=i,covered=bool(ok),paced=bool(paced),seconds=wall/frequency,sites=[j for j in range(num)if mask&(1<<j)]))
        else:
            must(0<=site<num and paced==0 and mask==0 and wall>=earliest,'bad status read')
            earliest=wall
            if not ok:bits[i]|=1<<site
            reads[site].append((i,ok,wall))
    must(seen=={k+1 for k,v in bits.items()if v and k+1<n},'unaccounted false observations')
    return reads,delays

def pack(observed,frequency):
    out=[]
    for tick,ok,ts in observed:
        if not out or out[-1]['complete'] or tick>out[-1]['last']+1:
            out.append(dict(first=tick,last=tick,ts=ts,ms=0.,reads=0,pending=0,complete=False))
        x=out[-1];x['last']=tick;x['complete']=bool(ok);x['pending']+=int(not ok);x['reads']+=1
        x['ms']=(ts-x['ts'])*1000/frequency
    return out

def first(mask):
    z=np.flatnonzero(mask)
    return int(z[0])if len(z)else None

def describe(t,program,names):
    fn=t.slot/'pending-000.bin'
    cfg=t.spec['options']['extra']
    enabled=cfg['LAB_REQUEST_PACE']=='pace'
    must(table(t.slot/'domain-000.tsv')['managed']==(83 if cfg['LAB_CLOCK']=='simulation'else 0),'clock coverage')
    reads,delays=decode(fn.read_bytes(),t.num,t.frequency,len(names),enabled)
    memo={str(k):dict(site=names[k]['owner'],total=len(seq),pending=sum(1-o for _,o,_ in seq),windows=pack(seq,t.frequency))
          for k,seq in reads.items()}
    names_seen={}
    with (t.slot/'observed-000.tsv').open(encoding='utf-8-sig')as file:
        for raw in file:
            code,name=raw.rstrip('\r\n').split('\t',1);must(int(code)not in names_seen,'key sequence')
            names_seen[int(code)]=name
    names_seen[0]=''
    z=lambda k:t(k).astype('i8')
    codes=z('skullKey');seconds=z('secondKey');count=z('equippedCount')
    must(set(codes)|set(seconds)<=set(names_seen),'gear code')
    transitions=np.flatnonzero(np.r_[True,(np.diff(codes)!=0)|(np.diff(seconds)!=0)|(np.diff(count)!=0)])
    builds=[[int(i),names_seen[codes[i]],names_seen[seconds[i]],int(count[i])]for i in transitions]
    commands=z('held');press=z('pressed');releases=z('released');prev=read(t.folder/'entry.json')
    flags=compare(commands,press,releases,int(prev['held']),z('inputClear'),z('inputBefore'),z('inputLast'))
    flags['binding']=(z('inputTime')!=z('unity'))|(z('inputSeen')!=ALL)|(z('inputEnabled')!=ALL)|(z('inputDuplicate')!=0)
    errors={k:int(v.sum())for k,v in flags.items()if v.any()}
    audit=account(t.slot/'meter-000.f64')
    must(audit['n']==t.num and not (set(audit['errors'])-{'pressed','released'}),'delivery')
    schedule=intervals(t.slot/'transitions-000.tsv',t)
    paid=sum(r['seconds']for r in delays if r['paced']and not r['covered'])
    must(paid<=schedule['delay_s']+.00001,'exclusive added wait')
    live=z('canInteract');proposal=z('proposed');index=np.flatnonzero(press&2048)
    events=[]
    for i in index:
        events.append(dict(tick=int(i),room=int(t('room')[i]),available=int(live[i]),loc=[float(t('px')[i]),float(t('py')[i])],
                        recommended=bool(proposal[i]&2048),skull=names_seen[codes[i]],items=int(count[i]),
                        blocked=int(t('blockedPrompt')[i]),current_map=bool(t('hasMap')[i])))
    return dict(name=t.slot.parent.name,frames=t.num,settings=program,queries=memo,waits=delays,exclusive_added_wait=paid,
        any_added=sum(not q['covered']and q['paced']for q in delays),all_pacing=schedule['delay_s'],
        pending_signals=len(delays),controls=events,equipment=builds,raw_errors=errors,
        unconfirmed=sum(n for k,n in errors.items()if not k.startswith('raw_')),skull_change=first(codes!=codes[0]),
        first_room3=first(t('roomNext')>=3),first_enemy=first(t('enemy')>0),elapsed=t.end['wall'],rate=t.end['rate'],
        terminal=t.end['terminal'],end={k:t.latest[k]for k in ['map','room','chapter','skull','nextSkull','items','kills','hp','damage','taken','gold']},
        source=sha(fn),states=sha(t.slot/'meter-000.f64'),tape=t.facts()['tape'])
def review(key,tag):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');spec=e/'work'/(slug(key)+'.json');p=read(spec)
    must(all(sha(here/k)==v for k,v in p['audit'].items()),'review registered')
    records={};services=[];grouped=defaultdict(list);pairs=[];bad=[]
    for cmd in p['jobs']:
        name=slug(cmd[0]);role=p['roles'][name];home=e/'实验'/name
        f=d/'builds'/cmd[cmd.index('--build')+1]/'calls.json';meta=read(f)
        must(sha(f)==p['calls']and read(home/'slot01/admission.json')['dll']==meta['library'],'observed library')
        s,r=service(home);t=Trace(home/'slot01')
        must(s['slots']==1 and s['episodes']==1 and s['controlled_inputs']==s['callback_count']and not s['sentinels']['query_faults'],'telemetry')
        source=e/'实验'/cmd[cmd.index('--tape')+1][6:]
        must(sha(source)==p['input_sha'][name],'tape identity')
        tapetest(t,source);result=describe(t,role,meta['sequence'])
        result['reserve_warnings']=s['resources']['pressure'];result['case']=s['case']
        if result['unconfirmed']or result['reserve_warnings']:bad.append(name)
        grouped[s['case']].append((result,t))
        services.append(s);records[name]=result
        print(name,role,result['first_room3'],result['skull_change'],result['pending_signals'],round(result['exclusive_added_wait'],4),result['unconfirmed'],result['reserve_warnings'])
    if len(records)>1:
        for k,values in grouped.items():
            for (v,x),(w,y)in itertools.combinations(values,2):
                a=paired(x,y)
                must(a['commands']['mask']['changed']==0,'not paired')
                pairs.append(dict(case=k,names=[v['name'],w['name']],roles=[v['settings'],w['settings']],extent=a['frames'],
                    same_end=all(a['endpoint'].values()),same_opening_rng=a['groups']['random']['prefix']>0,
                    observations=a['observations'],groups=a['groups']))
    q=e/'核验'/slug(tag);q.mkdir()
    save(q/'polls.json',dict(program=sha(Path(__file__)),input=sha(spec),cases=records,comparisons=pairs,unqualified=bad,
         limits='Copied return status only. Adjacent polls can come from distinct requests. No access to future completion. One interaction bit cannot establish reward or target identity.'))
    save(q/'services.json',services)
    print('RECORDED',len(records),'issues',bad)
    if bad:raise SystemExit(2)
if __name__=='__main__':review(*sys.argv[1:3])
