"""Complete field codec for the isolated local channel. No game or player state edits."""
from __future__ import annotations
import json,struct,math,time,hashlib,functools
from collections import Counter
from pathlib import Path
schema=Path(__file__).with_name('state_schema.json')
fields=json.loads(schema.read_bytes())
header=struct.Struct('<3I')
token=int(hashlib.sha256(schema.read_bytes()).hexdigest()[:7],16)
primitive={'Boolean':'?','Single':'f','Int32':'i','Int64':'q'}
scalar=[(k,t)for k,t in fields if t in primitive]
prefix=struct.Struct('<'+''.join(primitive[t]for k,t in scalar))
keys=[k for k,t in scalar]
types=dict(fields)
assert len(fields)==len(types)==368 and fields[:len(keys)]==[list(k)for k in scalar]
length=struct.Struct('<I')
rest=[(k,primitive.get(t[:-2])if t.endswith('[]')else'char')for k,t in fields[len(keys):]]
@functools.lru_cache(128)
def fmt(t,n):return struct.Struct('<'+str(n)+t)
def decode(data):
    if len(data)>4_194_304 or len(data)<header.size+prefix.size:raise ValueError('wire size')
    if header.unpack_from(data)!=(0x57495231,token,len(fields)):raise ValueError('unknown layout')
    out=dict(zip(keys,prefix.unpack_from(data,header.size),strict=True))
    off=header.size+prefix.size
    def text(n):
        nonlocal off
        if off+n>len(data):raise ValueError('truncated string')
        s=data[off:off+n].decode('utf8');off+=n;return s
    try:
        for k,t in rest:
            n=length.unpack_from(data,off)[0];off+=4
            if t=='char':v=text(n)
            elif n>262144:raise ValueError('large array')
            elif n==0:v=[]
            elif t is None:
                v=[]
                for i in range(n):
                    size=length.unpack_from(data,off)[0];off+=4
                    v.append(text(size))
            else:
                f=fmt(t,n);v=list(f.unpack_from(data,off));off+=f.size
            out[k]=v
    except struct.error as ex:raise ValueError('short frame')from ex
    if off!=len(data):raise ValueError('trailing wire data')
    return out
def verify(a,b):
    if a.keys()!=b.keys()or a.keys()!=types.keys():raise ValueError('unmatched fields')
    exact=0;seen=[]
    for k,t in fields:
        x=a[k];y=b[k]
        if type(x)==type(y) and x==y:exact+=1;continue
        if t=='Single':
            if all(math.isfinite(z)for z in (x,y))and struct.pack('<f',x)==struct.pack('<f',y):continue
        if t=='Single[]'and len(x)==len(y):
            f=fmt('f',len(x))
            if all(math.isfinite(z)for z in x+y)and f.pack(*x)==f.pack(*y):continue
        seen.append(k)
    return exact,seen
class ObservedChannel:
    """Pass the control response through the original authenticated transport."""
    def __init__(self,base,path):
        self.base=base;self.path=path;self.dual=0;self.samples=0;self.unmatched=Counter()
        self.same_values=0;self.bytes=0;self.read_ns=0;self.decode_ns=0
    @property
    def sock(self):return self.base.sock
    def call(self,op,**kwargs):
        resp=self.base.call(op,**kwargs)
        if 'wireBytes'in resp:
            n=resp['wireBytes']
            if type(n)is not int or not 0<n<4_194_304:raise ValueError('binary size')
            start=time.perf_counter_ns();body=self.base.reader.read(n)
            middle=time.perf_counter_ns()
            if len(body)!=n:raise OSError('incomplete message')
            decoded=decode(body);end=time.perf_counter_ns()
            self.bytes+=n;self.samples+=1
            self.read_ns+=middle-start;self.decode_ns+=end-middle
            if 'state'in resp:
                self.dual+=1
                raw,errors=verify(resp['state'],decoded)
                self.unmatched.update(errors);self.same_values+=raw
            else:resp['state']=decoded
        return resp
    def close(self):
        self.base.close()
        result=dict(samples=self.samples,dual=self.dual,schema=token,fields=len(fields),binary_bytes=self.bytes,
            dual_fields=self.dual*len(fields),direct_equality=self.same_values,field_errors=dict(self.unmatched),
            decode_ns=self.decode_ns,receive_ns=self.read_ns)
        with (self.path/'decode.json').open('x',encoding='utf8')as f:json.dump(result,f,sort_keys=True)
