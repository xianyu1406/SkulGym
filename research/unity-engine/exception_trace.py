"""Relate optional Unity error notifications to complete, original player logs.

A source line is not treated as a game tick. Stage evidence is only attributed
to independently matched callback prefixes with a verified input boundary.
"""
from pathlib import Path
from collections import Counter
import hashlib
import json
import csv
import re
import struct
import sys

def read(p):return json.loads(p.read_bytes())
def digest(p):
    with p.open('rb')as source:return hashlib.file_digest(source,'sha256').hexdigest()
def require(v,why):
    if not v:raise ValueError(why)
def signature(line):
    if not line:return ''
    name=line.strip().removeprefix('at ').split('(',1)[0].strip()
    return name.replace('::','.').replace(':','.')
def scan(lines):
    items=[];unloads=[];pending=[]
    for i,s in enumerate(lines):
        if 'Loaded Objects now:'in s:
            for r in pending:r['next_unload']=i+1
            pending.clear();unloads.append(i+1)
        kind=re.match(r'^([\w.]*Exception):',s)
        if kind:
            trace=[]
            for t in lines[i+1:i+5]:
                if not t.strip().startswith('at '):break
                normalized=signature(t)
                if normalized:trace.append(normalized)
            event=dict(line=i+1,kind=kind.group(1),method=trace[0]if trace else '',sample=trace,
                       previous_unload=unloads[-1]if unloads else None,next_unload=None,earlier_events=len(unloads))
            items.append(event);pending.append(event)
    return dict(records=items,unloads=unloads,lines=len(lines))
def align(observed,callbacks):
    # Never assign a timestamp to a repeated ambiguous method using only its name.
    primary=[r['method']for r in observed]
    active=[r for r in callbacks if r['kind']=='Exception']
    extra=[r for r in callbacks if r['kind']!='Exception']
    keys=[signature(r['method'])for r in active]
    complete=(keys==primary and all(keys))
    match=[dict(source=a['line'],callback=b)for a,b in zip(observed,active)] if complete else []
    return dict(identical=complete,matched=match,unmatched=len(observed)-len(match),
                absent=dict(Counter(primary)-Counter(keys)),additional=dict(Counter(keys)-Counter(primary)),
                assertions=extra)
def notifications(folder,tape):
    f=folder/'events.tsv';file=folder/'events.count'
    require(f.is_file()and file.is_file(),'missing diagnostics')
    hz,thread,completed,count,lost=map(int,file.read_text('utf-8-sig').split())
    with f.open('rt',encoding='utf-8-sig',newline='')as z:data=list(csv.DictReader(z,delimiter='\t'))
    require(hz>0 and completed==len(tape) and len(data)==count and lost>=0,'notification counters')
    last=-1;events=[]
    for r in data:
        a={k:int(r[k])for k in ('offset','tick','completed','unity','room','bosses','visible','button','thread')}
        tick=a['tick'];done=a['completed']
        require(last<=a['offset'] and -1<=tick<completed and 0<=done<=completed,'order')
        last=a['offset']
        if tick>=0:require(a['button']==tape[tick],'last observed button')
        phase=r['phase']
        resting=(phase in ('quit','export','inspect','settle'))
        controlled=phase=='action' and tick==done and tick>=0
        events.append(dict(a,phase=phase,health=float(r['health']),on_main=a['thread']==thread,
               after_controls=resting and done==completed,active=controlled,visible_at_sample=a['visible']>0,
               seconds=a['offset']/hz,**{k:r[k]for k in ('chapter','map','skull','first_visible','kind','method')}))
    return dict(events=events,missed=lost,header=digest(file),payload=digest(f))

def entry(root,tag):
    require(tag.isascii()and tag.replace('_','').isalnum(),'campaign label')
    g=root/'原生轨迹27'/tag;folder=g/'play-0001';event=folder/'episode.json';end=read(event)
    manifest=g/'report.json';v=read(manifest)
    require(v['game_status']==end['status']and len(v['runs'])==1 and v['runs'][0]['verified'],'campaign')
    buttons=folder/'actions.bin';keys=[t[0]for t in struct.iter_unpack('<I',buttons.read_bytes())]
    require(len(keys)==end['end']['frame'],'coverage')
    history={};counts={}
    for stage in sorted(g.iterdir()):
        if not stage.is_dir()or not(stage/'logs').is_dir():continue
        files=list((stage/'logs').glob('player-*.log'))
        require(len(files)==1,'native output')
        log=files[0];raw=scan(log.read_text('utf8',errors='replace').splitlines())
        counts[stage.name]=dict(Counter(t['method']for t in raw['records']))
        history[stage.name]=dict(raw,source=digest(log))
    live=history['play-0001']['records']
    cols=None
    if (folder/'events.tsv').is_file()or(folder/'events.count').is_file():
        notes=notifications(folder,keys)
        cols=dict(readout=notes,alignment=align(live,notes['events']))
    return dict(tag=tag,controls=len(keys),result=end['status'],source=digest(g/'opening.dat'),report=digest(manifest),
        actions=digest(buttons),episode=digest(event),logs=history,counts=counts,extra=cols)
def main(root,name,tags):
    require(tags and len(tags)==len(set(tags))and name.isascii()and name.replace('_','').isalnum(),'cohort')
    traces=[entry(root,t)for t in tags]
    for r in traces:
        x=r['extra']
        print(r['tag'],r['result'],len(r['logs']['play-0001']['records']),
              x['alignment']['identical']if x else 'unobserved',
              [(z['phase'],z['room'],z['active'])for z in x['readout']['events'][:5]]if x else [])
    doc=dict(code=digest(Path(__file__)),rows=traces,
        scope='Observed engine exception lines vs optional isolated observer. No timing attribution from text alone, no claims about affected actors from proximity.')
    out=root/(name+'.json')
    if out.exists():require(read(out)==doc,'repeat')
    else:
        with out.open('x',encoding='utf-8')as w:json.dump(doc,w,ensure_ascii=False,indent=1,sort_keys=True,allow_nan=False)
if __name__=='__main__':main(Path(sys.argv[1]),sys.argv[2],sys.argv[3:])
