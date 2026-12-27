"""Evaluate a within-checkpoint movement/valuation experiment from public controls.

No actor imports and no running-game API. The field names in the adapter
correspond to the independent native player trace.
"""
from pathlib import Path
from collections import Counter
import csv
import hashlib
import json
import struct
import gzip
import sys
import itertools

GROUPS={'A':('地形复查27','pathread27'),'B':('精华估值27','worthpilot27'),
        'C':('真实交互范围27','contact27'),'D':('交互与估值27','coupled27')}
ORDER=('Aa','Ba','Bb','Ab','Ca','Da','Db','Cb')
def must(p,reason):
    if not p:raise ValueError(reason)
def read(p):return json.loads(p.read_bytes())
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def rows(path):
    with path.open('r',encoding='utf-8-sig',newline='')as f:yield from csv.DictReader(f,delimiter='\t')
def summarize(snapshot,tape,actions,path):
    first=snapshot[0]['room']
    before=list(itertools.takewhile(lambda r:r['room']==first,snapshot));after=snapshot[len(before):]
    region=[z for z in actions if z['room']==first]
    seen={k:v for s in before for k,v in zip(s['objectIds'],s['objectNames'])}
    focus_ids={k for k,n in seen.items()if n.startswith(('InteractionInvoker/','Elevator/','BossGate/'))}
    goal_keys=[];sampled=0
    for x in before:
        k=x['interacting'];i=x['frame']
        if k in focus_ids and k in x['objectIds']:
            j=x['objectIds'].index(k);valid=x['objects'][6*j+2:6*j+5]==[1.,1.,1.]
            if valid:
                sampled+=1
                if tape[i]&2048 and (i==0 or not tape[i-1]&2048):
                    goal_keys.append(dict(t=i,x=x['footX'],y=x['footY'],name=seen[k],why=x['why'],focused=k,object_index=j))
    changes=[dict(t=b['frame'],old=a['essence'],new=b['essence'])for a,b in zip(before,before[1:])if a['essence']!=b['essence']]
    repeated=sum(b['new']==a['old']and b['old']==a['new']for a,b in zip(changes,changes[1:]))
    quotes=[];executed=[]
    for z in region:
        if z['chosen'].startswith('act '):
            executed.append(dict(t=z['frame'],name=z['chosen'][4:],key=tape[z['frame']]))
        for b in z['bids']:
            if b['offer'].startswith('Quintessence|'):
                quotes.append(dict(t=z['frame'],item=b['offer'],advantage=b['marginal'],
                     action=b['action'],reason=b['reason'],support=b['extra'],price=b['price']))
    attempts=[x for x in executed if x['name'].startswith('Quintessence ')]
    story=[x for x in executed if x['name']=='story']
    travel=[x for x in path if int(x['room'])==first and x['requested']=='1' and x['why'].startswith('story ')]
    focused=[x for x in travel if int(x['focused'])in focus_ids]
    motion=Counter(x['movement'] for x in travel)
    support=[(int(t['tick']),int(t['from']))for t in travel if t['ground']=='1']
    visits=[dict(frame=next(seq)[0],platform=k)for k,seq in itertools.groupby(support,lambda x:x[1])]
    spans=Counter(f"{a['platform']}>{b['platform']}"for a,b in zip(visits,visits[1:]))
    return dict(room=first,map=before[0]['map'],head=before[0]['skull'],initial=before[0]['essence'],
       gear=sorted({q['item']for q in quotes}),quotes=quotes,intentions=executed,swaps=changes,alternations=repeated,
       close=before[-1]['essence'],attempts=len(attempts),trace_requests=len(travel),focused_travel=len(focused),
       airborne_focused=sum(x['ground']=='0'for x in focused),motion=dict(motion),ground_visits=visits,
       transitions=dict(spans),valid_popup_samples=sampled,attempted_exit=story,interaction=goal_keys,
       first_next=after[0]['frame']if after else None,chapter_after=after[-1]['chapter']if after else None,
       advanced=bool(after and any(b['chapter']!=before[0]['chapter']for b in after)))
def audit(root,code):
    folder,prefix=GROUPS[code[0]];name=prefix+code[1]
    h=root/folder;g=root/'原生轨迹27'/name;f=g/'play-0001'
    experiment=h/(name+'.plan.json');record=h/(name+'.review.json');q=read(experiment);v=read(record)
    command=f/'actions.bin';observed=f/'states.jsonl.gz';control=f/'episode.json'
    event=f/'decisions.jsonl';clock=f/'steering.tsv';graph=f/'graph.tsv'
    must(q['ticks']==48000 and q['recipe']==1 and q['input']=='newgoal27_1'and q['runs']==1 and
         q['runtime']=='single'and v['study']==sha(experiment)and q['rule']['code']==sha(h/'case_runner.py')and
         q['rule']['program']and v['goal']==q['rule']['file']and v['states']==sha(observed)and v['controls']==sha(command)
         and v['cold']==sha(g/'reopen-0001/observed.json')and v['report']==sha(g/'report.json'),'protocol')
    a=read(g/'initial/observed.json');r=read(g/'reopen-0001/observed.json')
    parent=g.parent/'newgoal27_1'
    must(v['start']==sha(g/'opening.dat')==sha(parent/'latest.dat')and not(g/'opening.dat').samefile(parent/'latest.dat')and
        a==read(parent/'reopen-0001/observed.json')and
        v['checkpoint']==sha(g/'latest.dat')==sha(f/'native-slot/checkpoint.dat') and
        a['witch']==r['witch']and a['unlocked']==r['unlocked']and not v['additions']and not v['disagreements'],'commit')
    result=read(control)
    tape=[d[0]for d in struct.iter_unpack('<I',command.read_bytes())]
    must(len(tape)==result['end']['frame']==v['clock']['controls'] and
         v['game_status']==result['status'] and result['arrived'],'record')
    with gzip.open(observed,'rt',encoding='utf-8-sig')as stream:
        keys=('frame','chapter','room','map','footX','footY','essence','skull','interacting','objectNames','objectIds','objects','why')
        snapshots=[{k:t.get(k)for k in keys}for t in map(json.loads,stream)]
    paths=list(rows(clock));surfaces=list(rows(graph))
    must(snapshots and paths and surfaces and all(0<=int(z['tick'])<len(tape) and int(z['mask'])==tape[int(z['tick'])]for z in paths),'actuation')
    with event.open('r',encoding='utf-8-sig')as stream:
        analysis=summarize(snapshots,tape,list(map(json.loads,stream)),paths)
    print(code,v['game_status'],len(tape),analysis['attempts'],len(analysis['swaps']),analysis['focused_travel'],
          analysis['first_next'],analysis['advanced'],[(e['t'],round(e['y'],3))for e in analysis['interaction'][:3]])
    return dict(code=code,label=name,goal=v['goal'],opening=v['start'],program=q['rule']['program'],status=v['game_status'],
        reports={t.name:sha(t)for t in (command,observed,control,event,clock,graph,record,experiment)},
        controls=len(tape),clock=v['clock'],full_completion=v['technical'],sampled=v['observed'],unconfirmed=v['unobserved'],
        checkpoint=v['checkpoint'],graphs=len(surfaces),motion_samples=len(paths),activity=analysis)
def run(root,tag,n):
    must(n in (4,8)and tag.isascii()and tag.replace('_','').isalnum(),'batch')
    data=[audit(root,key)for key in ORDER[:n]]
    must(len({x['opening']for x in data})==len({x['goal']for x in data})==1 and
        len({x['program']for x in data})==n//2,'replication')
    report=dict(method=sha(Path(__file__)),rows=data,
        scope='Exploratory, dependent episodes. Auditing a bounded movement test does not change the original end-of-game failure flags. Movement locations are diagnostic; not recommended target coordinates.')
    out=root/(tag+'.json')
    if out.exists():must(read(out)==report,'repeat')
    else:
        with out.open('x',encoding='utf8')as f:json.dump(report,f,indent=1,sort_keys=True,ensure_ascii=False,allow_nan=False)
if __name__=='__main__':run(Path(sys.argv[1]),sys.argv[2],int(sys.argv[3]))
