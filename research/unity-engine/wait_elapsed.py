"""Verify completed and censored real-time waits from their actual reads.
Only elapsed-time comparisons, never the waiting object's internal state.
"""
from __future__ import annotations
import math,struct

HEAD=struct.Struct('<7i')
ROW=struct.Struct('<iiiff')

def ensure(x,why):
    if not x:raise ValueError(why)
def f32(x):
    return struct.unpack('<f',struct.pack('<f',x))[0]
def events(data):
    ensure(len(data)>=HEAD.size,'incomplete header')
    version,start,stop,n,count,unobserved_reads,unobserved_returns=HEAD.unpack_from(data)
    ensure(version==1 and 0<=start<stop and 0<=count<=128 and 0<=n<=32768 and
         min(unobserved_reads,unobserved_returns)>=0 and len(data)==HEAD.size+n*ROW.size,'size')
    records=list(ROW.iter_unpack(data[HEAD.size:]))
    last=-1;items=[]
    for kind,index,frame,duration,value in records:
        ensure(kind in range(4) and last<=frame<=stop-start and
           math.isfinite(duration) and math.isfinite(value),'chronology')
        if kind==0:
            ensure(index==len(items) and value==0,'creation')
            items.append(dict(birth=frame,length=duration,records=[]))
        else:
            ensure(0<=index<len(items),'unknown wait')
            items[index]['records'].append([kind,frame,duration,value])
        last=frame
    ensure(len(items)==count,'object coverage')
    return dict(start=start,stop=stop,n=n,objects=items,other_reads=unobserved_reads,other_results=unobserved_returns)

def validate(stream,origin=None):
    doc=events(stream);answer=[];calls=[];virtual=0
    for i,item in enumerate(doc['objects']):
        reads=[];runs=[];trial=None
        for kind,frame,duration,value in item['records']:
            if kind in (1,2):
                ensure(0<=value and len(reads)<2,'clock readings')
                if kind==2:
                    ensure(origin is not None and f32(f32(origin)+f32(frame/60.))==value,'unexpected virtual clock')
                    virtual+=1
                reads.append((kind,frame,duration,value));continue
            ensure(value in (0.,1.)and reads and all(k[1]==frame for k in reads),'return value')
            if trial is None:
                ensure(len(reads)==2,'expected first two clocks')
                birth=reads[0]
                deadline=f32(birth[3]+birth[2])
                trial=dict(first=frame,delay=birth[2],deadline=deadline,start=birth[3],basis=birth[0],
                    polls=0,unchanged=0,missed=0,last=None,first_mismatch=None,released=None)
            else:ensure(len(reads)==1,'additional clock reads')
            poll=reads[-1]
            ensure(poll[0]==trial['basis']and poll[3]>=trial['start'],'one clock domain')
            if trial['polls']>0:
                ensure(frame>=trial['last'],'poll order')
                trial['unchanged']+=int(frame==trial['last'])
            predicted=poll[3]<trial['deadline']
            trial['last']=frame;trial['polls']+=1
            if predicted!=bool(value):
                if trial['first_mismatch']is None:trial['first_mismatch']=frame
                trial['missed']+=1
            trial['last_value']=poll[3]
            calls.append((i,frame,int(value),poll[0]))
            reads=[]
            if not value:
                trial['released']=frame
                runs.append(trial);trial=None
        ensure(not reads,'missing result')
        if trial is not None:runs.append(trial)
        for r in runs:
            r['intervals']=r['last']-r['first']
            r['seconds']=r['last_value']-r['start']
            r['rounding']=r['deadline']-(r['start']+r['delay'])
        answer.append(dict(index=i,birth=item['birth'],duration=item['length'],segments=runs))
    return dict(begin=doc['start'],end=doc['stop'],objects=len(answer),recorded_events=doc['n'],
        unobserved_reads=doc['other_reads'],unobserved_returns=doc['other_results'],
        virtual=virtual,polls=len(calls),releases=sum(1 for k in calls if not k[2]),
        predictions_wrong=sum(x['missed']for q in answer for x in q['segments']),
        incomplete=sum(x['released']is None for q in answer for x in q['segments']),
        never_polled=sum(not x['segments']for x in answer),items=answer)
