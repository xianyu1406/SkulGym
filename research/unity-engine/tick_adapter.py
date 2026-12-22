"""Two adapters for actual engineering traces. No imports from the running bridge."""
from tick_contract import Tick,contrast
from evidence import Trace,read,sha,must,np
import gzip
from pathlib import Path

class TraceAdapter:
    def __init__(self,slot,tape,episode=0):
        self.t=Trace(slot,episode);t=self.t
        self.raw=np.fromfile(tape,dtype='<i4')
        must(len(self.raw)>=t.num,'request coverage')
        self.identity=('Skul',t.layout['unity'],t.spec['options']['case'],sha(Path(slot)/'start.json'),
             str(t.spec['case']['request']),sha(tape),'mask18/v1')
        self.terminal=t.end['terminal']
        base=read(t.folder/'entry.json')
        self.start={k:base.get(k)for k in ('seed','chapter','map','difficulty','traits','tech','unlocked','skull','hp','items','gold')}
        if t.layout['random']:self.start['rng']=tuple(int(t('random'+k)[0])for k in 'ABCD')
    def __iter__(self):
        t=self.t;ix=t.at
        for j,r in enumerate(t.a):
            def v(k):return r[ix[k]].item()
            k=int(v('unity'))
            must(v('unityNext')==k+1 and not v('readerr'),'post-state')
            fixed=int(v('fixedNext')-v('fixed'));dt=v('delta')
            fields=dict(pre_seconds=dt,physics=fixed)
            if t.layout['body']:
                for name in ('px','py','hp','damage','taken','kills','bosses','gold','roomNext','bone','seed'):fields[name]=v(name)
            if t.layout['random']:fields['rng']=tuple(int(v('random'+n))for n in 'ABCD')
            yield Tick(int(v('tick')),k,int(v('bind')),int(self.raw[j]),int(v('held')),int(v('sampled')),(1<<18)-1,fields,fixed,dt)

class NativeReplay:
    def __init__(self,location):
        d=Path(location);q=read(d/'manifest.json');b=read(d/'checkpoint.json')
        self.path=d/'slot01/timeline.jsonl.gz'
        must(sha(self.path)==b['timeline'],'timeline integrity')
        script=d.parent/q['tape_source']/'slot01/actions.bin'
        must(sha(script)==q['tape'],'input identity')
        self.actions=np.fromfile(script,dtype='<i4')
        self.identity=('Skul',b['input_identity'],q['tape'],'mask18/v1')
        self.terminal=b['terminal'];self.frames=b['frames']
        with gzip.open(self.path,'rb')as fp:entry=__import__('json').loads(next(fp))
        self.start={k:entry[k]for k in ('chapter','map','mapKinds','seed','hp','gold','traits','skull','segments','tiles')}
    def __iter__(self):
        import json
        with gzip.open(self.path,'rb')as fp:
            first=json.loads(next(fp));prior=first['unityFrame'];n=0
            for n,line in enumerate(fp,1):
                row=json.loads(line);must(not row['sensorError']and row['unityFrame']==prior+1,'observation')
                state={k:row[k]for k in ('chapter','map','hp','gold','damage','taken','kills','items','skull','x','y')}
                yield Tick(row['frame']-1,prior,row['bindFrame'],int(self.actions[n-1]),row['held'],row['sampled'],(1<<18)-1,state)
                prior=row['unityFrame']
            must(n==self.frames,'truncated archive')
