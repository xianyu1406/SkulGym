"""Derive support transfers from measured contacts without planner age or proposal counts."""
from __future__ import annotations
import csv,json,hashlib,argparse,collections
from pathlib import Path
from route_cycles import examine,sha

def derive(run,expected):
    filename=run/'steering.tsv'
    assert expected['files']['steering.tsv']==sha(filename)
    with filename.open(encoding="utf-8-sig")as g:
        rows=list(csv.DictReader(g,delimiter='\t'))
    groups={};missing=collections.Counter()
    for v in expected['contacts']:
        if v['layout']:groups[(v['room'],v['version'])]=v['layout']
    lookup=expected.get('layouts',{})
    contacts=[]
    busy=0
    for i,(a,b) in enumerate(zip(rows,rows[1:])):
        if a['requested']!='1' or a['ground']!='1' or a['actorReady']!='1' or a['inputLock']=='1':continue
        src=int(a['from'])
        if src<0:continue
        if b['ground']=='1'and (b['from']==a['from']or b['from']=='-1'):continue
        t=int(a['tick']);room=int(a['room']);version=int(a['version'])
        c=dict(tick=t,room=room,version=version,layout=lookup.get(str(room)+'.'+str(version),groups.get((room,version))),
               form=a['head'],source=src,target=int(a['target']),observed=-1,age=0,op=int(a['movement']),
               x=float(a['x']),y=float(a['y']),motion=a['action'],goal=int(a['to']),
               jumped=bool(int(a['mask'])&16),ceiling=False,other_input=False,
               bump_ticks=0,interrupted=0,max_up=0,switched=False,end='censored')
        if int(b['tick'])!=t+1:missing['noncontiguous']+=1;continue
        if t<busy:raise ValueError('overlapping flight')
        last=a
        for j in range(i+1,min(i+182,len(rows))):
            q=rows[j]
            c['age']=int(q['tick'])-t
            if int(q['tick'])-int(last['tick'])!=1:
                c['end']='gap';break
            if (q['room'],q['version'],q['head'])!=(a['room'],a['version'],a['head']):
                c['end']='changed';break
            if q['sampled']!='262143' or q['held']!=last['mask']:
                c['end']='unconfirmed';break
            if q['actorReady']!='1' or q['inputLock']=='1':
                c['end']='locked';break
            c['other_input']|=bool(int(last['mask'])&~(1|2|8|16|32))
            c['ceiling']|=q['ceiling']=='1'
            c['bump_ticks']+=int(q['ceiling'])
            c['max_up']=max(c['max_up'],float(q['vy']))
            c['interrupted']+=int(q['requested']=='1'and q['age']=='0'and q['ground']=='0')
            if q['ground']=='1':
                target=int(q['from']);c['observed']=target;c['landX']=float(q['x']);c['landY']=float(q['y'])
                c['end']=('unknown' if target<0 else 'returned'if target==src else 'hit' if target==c['target']else 'intermediate')
                busy=t+c['age'];break
            if q['requested']=='1':
                c['switched']|=q['to']!=a['to'] or abs(float(q['goalX'])-float(a['goalX']))>.35 or abs(float(q['goalY'])-float(a['goalY']))>.35
            else:c['switched']=True
            last=q
        contacts.append(c)
    events=dict(tag=expected['tag'],files=expected['files'],contacts=contacts)
    report=examine(run,events)
    pads=set()
    graph=run/'graph.tsv'
    assert sha(graph)==expected['files']['graph.tsv']
    with graph.open(encoding='utf8')as f:
        for z in csv.DictReader(f,delimiter='\t'):
            if z['kind']=='ground'and int(z['flags'])&2:pads.add((int(z['room']),int(z['version']),int(z['id'])))
    impulses=[z for z in contacts if (z['room'],z['version'],z['source'])in pads and z['max_up']>0 and not z['jumped']]
    final=[z for z in impulses if z['observed']>=0]
    return dict(tag=expected['tag'],source=sha(filename),measured=contacts,omitted=missing,
                metrics=dict(n=len(contacts),resolved=sum(z['observed']>=0 for z in contacts),
                    returns=sum(z['end']=='returned'for z in contacts),
                    rebound=len(impulses),known_rebound=len(final),landed=sum(z['end']=='hit'for z in final),
                    hit_top=sum(z['ceiling']for z in final),reset_in_air=sum(bool(z['interrupted'])for z in contacts)),
                impulses=[z['tick']for z in impulses],cycles=report)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('root',type=Path);p.add_argument('summary',type=Path);p.add_argument('out',type=Path)
    p.add_argument('labels',nargs='+')
    a=p.parse_args();all=[]
    for tag in a.labels:
        c=json.loads((a.summary/(tag+'.contacts.json')).read_bytes())
        assert c['tag']==tag
        rec=derive(a.root/tag/'play-0001',c);all.append(rec)
        print(tag,rec['metrics'],rec['cycles']['revisits'],rec['cycles']['repeated_controls'])
    with a.out.open('x',encoding='utf8')as g:json.dump(dict(method=sha(Path(__file__)),runs=all),g,indent=1,allow_nan=False,sort_keys=True)
if __name__=='__main__':main()
