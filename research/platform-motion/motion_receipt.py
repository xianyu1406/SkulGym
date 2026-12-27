"""Check final navigation button, acknowledgement, and physical effect independently."""
from __future__ import annotations
import argparse, collections, csv, hashlib, json, math, struct
from pathlib import Path

def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()

def rows(folder):
    with (folder/'steering.tsv').open(encoding='utf8')as f:
        by={int(r['tick']):r for r in csv.DictReader(f,delimiter='\t')}
    tape=(folder/'actions.bin').read_bytes()
    for t,x in by.items():
        key=int(x['mask'])
        if not (key&16 and x['requested']=='1'and x['ground']=='1'and int(x['held'])&16==0):continue
        if key!=struct.unpack_from('<I',tape,4*t)[0]:raise ValueError('button')
        tag=x['action']or 'none'
        z=by.get(t+1)
        info=dict(t=t,form=x['head'],action=tag,stage=int(x['room']),support=int(x['from']),key=key,
                  reason=x['why'],op=int(x['movement']),directed=bool(int(x.get('guided',0))),outcome='absent')
        if z:
            known=z['room']==x['room']and z['version']==x['version']and x['head']==z['head']
            ack=int(z['sampled'])==262143 and int(z['held'])==key
            outcome=('changed' if not known else 'unconfirmed'if not ack else
                     'locked' if z['inputLock']=='1'or z['actorReady']!='1'else
                     'departed' if z['ground']=='0'else 'ground')
            info.update(outcome=outcome,dy=float(z['y'])-float(x['y']),dx=float(z['x'])-float(x['x']),
                        next_action=z['action'],ceiling=int(z['ceiling']),observed_button=ack)
            if outcome=='ground':
                for age in range(2,62):
                    u=by.get(t+age)
                    if not u or u['room']!=x['room']or x['head']!=u['head']or u['inputLock']=='1':break
                    if u['ground']=='0':info["late"]=age;break
                    if int(u['mask'])&16 and int(u['held'])&16==0:info["next_command"]=age;break
        yield info

def analyze(folder,events):
    f=folder/'steering.tsv'
    assert sha(f)==events["files"]["steering.tsv"]
    jumps=list(rows(folder))
    activity=collections.defaultdict(collections.Counter)
    missing=collections.Counter()
    for z in jumps:activity[z['action']][z['outcome']]+=1
    by={z['t']:z for z in jumps}
    repl=[c for c in events['contacts']if c['end']=='replaced']
    for c in repl:
        if c['tick']in by:
            t=by[c['tick']]
            missing[t['action']+'/'+t['outcome']]+=1
        else:missing['no verified jump edge']+=1
    return dict(run=events['tag'],observed=sha(f),counts=activity,replaced=missing,
                late=sum('late'in x for x in jumps),commands=jumps)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    for n in ['folder','contacts','output']:p.add_argument(n,type=Path)
    a=p.parse_args()
    r=analyze(a.folder,json.loads(a.contacts.read_bytes()))
    with a.output.open('x',encoding='utf8')as f:json.dump(r,f,ensure_ascii=False,indent=1,sort_keys=True)
    print(r['run'],{k:dict(v)for k,v in r['counts'].items()},dict(r['replaced']),r['late'])
