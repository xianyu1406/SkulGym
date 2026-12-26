"""Transport exact input masks with a frame-indexed payload. Standard library only."""
from __future__ import annotations
import base64,struct,binascii
MAX=960
def masks(values):
    seq=list(values)
    if not 1<=len(seq)<=MAX:raise ValueError('empty or oversized input batch')
    for x in seq:
        if type(x)is not int or not 0<=x<1<<18 or (x&3)==3 or (x&12)==12:raise ValueError('invalid mask')
    return seq
def pack(values,offset):
    if type(offset)is not int or not 0<=offset<=1200000:raise ValueError('offset')
    seq=masks(values)
    if offset+len(seq)>1200000:raise ValueError('extent')
    out=b''.join(q.to_bytes(3,'little')for q in seq)
    payload=base64.b64encode(out).decode('ascii')
    if len(payload)!=4*len(seq):raise ValueError('wrong length')
    return dict(frames=len(seq),samples=payload,sampleFirst=offset)
def unpack(data,expected):
    if type(data.get('sampleFirst'))is not int or expected!=data['sampleFirst']:raise ValueError('unexpected packet')
    n=data['frames'];s=data['samples']
    if type(n)is not int or not 1<=n<=MAX or expected<0 or expected+n>1200000 or not isinstance(s,str)or len(s)!=4*n:raise ValueError('input length')
    try:b=base64.b64decode(s,validate=True)
    except (ValueError,binascii.Error)as ex:raise ValueError('encoding')from ex
    if len(b)!=3*n:raise ValueError('word count')
    return masks(int.from_bytes(b[i:i+3],'little')for i in range(0,len(b),3))
def account(doc,frames):
    if type(frames)is not int or frames<=0 or len(doc)<24 or len(doc)%12:raise ValueError('packet ledger')
    rows=list(struct.iter_unpack('<iii',doc))
    total,pending,last=rows.pop()
    if last!=-1 or total!=frames:raise ValueError('invalid footer')
    prior=0;extent=0
    for i,(offset,n,source)in enumerate(rows):
        if offset!=extent or not 1<=n<=MAX or source<=prior:raise ValueError('broken sequence')
        extent+=n;prior=source
    if extent-pending!=total or not 0<=pending<rows[-1][1]:raise ValueError('tail')
    return dict(packets=len(rows),used=total,sent=extent,unused=pending,complete=not pending,
         payload=4*extent,sizes=[x[1]for x in rows])
