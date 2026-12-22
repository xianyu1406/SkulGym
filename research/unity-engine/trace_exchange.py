"""A small, game-independent, streaming exchange format. Standard library only.
Use a closed trace twice: first to validate coverage, then for comparison.
No plugins, game APIs, user environment, model files, or network access.
"""
from __future__ import annotations
from dataclasses import asdict
from pathlib import Path
import argparse,gzip,hashlib,json
from tick_contract import Tick,Mismatch,contrast
from phase_gate import feasible,status

SCHEMA='controlled-ticks/1'
LIMIT=4*1024*1024
def require(yes,reason):
    if not yes:raise Mismatch(reason)
def encode(row):
    raw=(json.dumps(row,ensure_ascii=False,allow_nan=False,sort_keys=True,separators=(',',':'))+'\n').encode('utf-8')
    require(len(raw)<=LIMIT,'single record too large')
    return raw
def keytypes(row):
    for k in ('index','engine','input_at','requested','applied','observed','required'):
        require(type(row.get(k))is int,'missing or noninteger '+k)
    require(type(row.get('state'))is dict,'declared state required')
    require(all(isinstance(k,str)and k and not k.startswith('@') for k in row['state']),'reserved field')
    require(row.get('seconds')is None or type(row['seconds'])in (int,float),'duration')
    require(type(row['engine'])is int and row['engine']>=0,'engine tick')
def reject_duplicate(items):
    result={}
    for k,v in items:
        require(k not in result,'duplicate JSON field')
        result[k]=v
    return result
def line(stream):
    raw=stream.readline(LIMIT+1)
    require(0<len(raw)<=LIMIT and raw.endswith(b'\n'),'incomplete or unbounded record')
    v=json.loads(raw,object_pairs_hook=reject_duplicate)
    require(type(v)is dict,'record must be an object')
    require(raw==encode(v),'expected canonical export')
    return v,raw

def write(episode,target):
    """Export an Episode to a fresh .jsonl.gz. The footer is not an authentication scheme."""
    path=Path(target)
    require(path.name.endswith('.jsonl.gz')and path.resolve()==path.absolute(),'unlinked .jsonl.gz required')
    require(episode.identity and all(type(k)is str and k for k in episode.identity),'missing scenario identity')
    require(type(episode.start)is dict and episode.start and type(episode.terminal)is str and episode.terminal,'closed episode required')
    h=hashlib.sha256();previous=None;n=0
    with gzip.open(path,'xb',compresslevel=2)as out:
        header=encode(dict(schema=SCHEMA,identity=list(episode.identity),start=episode.start,terminal=episode.terminal))
        out.write(header);h.update(header)
        for tick in episode:
            rec=asdict(tick);keytypes(rec);tick.check(n,previous)
            row=encode(rec);out.write(row);h.update(row)
            previous=tick.engine;n+=1
        require(n>0,'empty record')
        out.write(encode(dict(complete=True,inputs=n,checksum=h.hexdigest())))
    return n,h.hexdigest()

class Tape:
    def __init__(self,file):
        self.file=Path(file)
        with gzip.open(self.file,'rb')as f:meta,self.header=line(f)
        require(meta.get('schema')==SCHEMA and type(meta.get('identity'))is list and meta['identity'] and
                all(type(q)is str and q for q in meta['identity']),'input protocol')
        require(type(meta.get('terminal'))is str and meta['terminal']and type(meta.get('start'))is dict and meta['start'],'entry')
        self.start=meta['start'];self.identity=tuple(meta['identity']);self.terminal=meta['terminal']
    def __iter__(self):
        n=0;prev=None
        with gzip.open(self.file,'rb') as f:
            _,raw=line(f);require(raw==self.header,'record changed')
            h=hashlib.sha256(raw)
            while True:
                value,raw=line(f)
                if value.get('complete')is True:
                    require(n>0 and value==dict(complete=True,inputs=n,checksum=h.hexdigest()),'incomplete or changed observations')
                    require(f.read(1)==b'','unexpected trailing data')
                    return
                keytypes(value);t=Tick(**value);t.check(n,prev)
                h.update(raw);n+=1;prev=t.engine
                yield t

class Projection:
    # Missing telemetry and explicit null both mean unknown. Preserve JSON
    # types (including false versus zero) in comparisons.
    def __init__(self,tape):
        self.source=tape
        self.start={k:encode(v) for k,v in tape.start.items()}
        self.identity=tape.identity;self.terminal=tape.terminal
    def __iter__(self):
        for row in self.source:
            state={k:encode(v)for k,v in row.state.items()if v is not None}
            if row.physics is not None:state['@fixed']=encode(row.physics)
            if row.seconds is not None:state['@seconds']=encode(row.seconds)
            yield Tick(row.index,row.engine,row.input_at,row.requested,row.applied,row.observed,row.required,state,row.physics,row.seconds)
def compare(left,right,fields):
    for name in fields:
        require(name and (not name.startswith('@')or name in ('@fixed','@seconds')),'reserved channel')
    return contrast(Projection(Tape(left)),Projection(Tape(right)),tuple(fields))
def inspect(file):
    a=Tape(file);keys=set();length=0
    for t in a:
        length+=1;keys.update(t.state)
        require(not any(k.startswith('@')for k in t.state),'reserved field name')
    return dict(inputs=length,fields=sorted(keys),terminal=a.terminal,schema=SCHEMA)
def command():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(required=True,dest='action')
    check=sub.add_parser('inspect');check.add_argument('file')
    pair=sub.add_parser('compare');pair.add_argument('left');pair.add_argument('right');pair.add_argument('fields',nargs='+')
    p=sub.add_parser('phase')
    p.add_argument('--period',type=float,required=True);p.add_argument('--reference',type=float,required=True)
    p.add_argument('--candidate',type=float,required=True);p.add_argument('elapsed_seconds',nargs='+',type=float)
    a=parser.parse_args()
    if a.action=='inspect':result=inspect(a.file)
    elif a.action=='compare':result=compare(a.left,a.right,a.fields)
    else:
        window=feasible(a.reference,a.period,a.elapsed_seconds)
        result=dict(lower_inclusive=window[0],upper_exclusive=window[1],timing_only=status(a.candidate,a.period,window))
    print(json.dumps(result,ensure_ascii=False,allow_nan=False,indent=2))
if __name__=='__main__':command()
