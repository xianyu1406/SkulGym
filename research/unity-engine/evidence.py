"""Standalone validators for the fixed clock telemetry, resource grid and input tape."""
from __future__ import annotations
import csv,gzip,hashlib,itertools,json,math,os,sys,struct,statistics
from collections import Counter
from pathlib import Path
for k in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):os.environ[k]='1'
import numpy as np
from engine_run import read,sha,save,must
KEYS=('tick','mask','held','sampled','bind','pressed','released')
GROUPS={'position':('px','py','vx','vy','floor'),'health':('hp','hpmax','taken'),'combat':('damage','kills','bosses'),
        'inventory':('gold','bone'),'room':('roomNext','seed'),'physics':('fixedNext','fixed'),'scaled':('delta','fixedDt','speed'),
        'random':('randomA','randomB','randomC','randomD')}
def count(x):return int(np.count_nonzero(x))
def distribution(x):
    if len(x)==0:return None
    q=np.quantile(x,[.5,.95,.99])
    return dict(n=len(x),mean=float(np.mean(x)),median=float(q[0]),p95=float(q[1]),p99=float(q[2]),maximum=float(np.max(x)))
def differences(bad,offset=0):
    n=len(bad);which=np.flatnonzero(bad)
    return dict(n=n,changed=len(which),first=int(which[0])+offset if len(which)else None,
        exact_fraction=1-len(which)/n if n else None,prefix=int(which[0])if len(which)else n)
def readrows(p):
    with (gzip.open(p,'rt',encoding='utf8')if p.suffix=='.gz'else p.open('r',encoding='utf8'))as f:
        for l in f:yield json.loads(l)
class Trace:
    def __init__(self,slot,episode=0):
        self.slot=Path(slot);self.folder=self.slot/('e%03d'%episode)
        self.exit=read(self.slot/'exit.json')
        self.spec=read(self.slot.parent/'manifest.json')
        self.recording=(self.slot/('sample-%03d'%episode)) if self.spec['options'].get('extra',{}).get('LAB_WARM')=='1'else self.slot
        self.end=read(self.folder/'result.json')
        self.latest=read(self.folder/'latest.json')
        self.num=self.end['frames'];self.columns=[];self.layout=None;self.a=None
        base='meter-%03d'%episode;schema=self.slot/(base+'.layout')
        must(self.exit['profile_same']and self.exit['exited']and self.exit['removed']and not self.exit['forced']and self.exit['code']==0,'exit')
        must(self.num==self.latest['frame']==self.end['endpoint']['frame']and self.num>0,'endpoint')
        must(self.latest['difficulty']==self.spec['case']['request']['difficulty'] and self.latest['traits']==self.spec['case']['request']['traits'],'profile')
        if schema.exists():
            desc=schema.read_text(encoding='utf-8-sig').splitlines()
            self.columns=desc[0].split();self.frequency=int(desc[1]);self.at={k:i for i,k in enumerate(self.columns)}
            must(self.frequency>0 and len(self.at)==len(self.columns),'field mapping')
            self.layout=dict(unity=desc[2],graphics=desc[3],role=desc[4],heap=desc[5],workers=int(desc[6]),vsync=int(desc[7]),
                launch_capture=int(desc[8]),launch_target=int(desc[9]),body=desc[10]=='True',random=desc[11]=='True',detail=desc[12]=='True')
            must(self.layout['graphics']=='Null'and self.layout['role']==self.end['mode'],'null graphics and role')
            stream=self.slot/(base+'.f64')
            if stream.exists():
                self.a=np.memmap(stream,dtype='<f8',mode='r').reshape(-1,len(self.columns))
                must(len(self.a)==self.num and np.isfinite(self.a).all(),'trace extent')
        self.witness=self.slot/(base+'.jsonl.gz')
        if not self.witness.exists():self.witness=self.folder/'per_step.jsonl'
    def __call__(self,name):return self.a[:,self.at[name]]
    def facts(self):
        m=self.end;num=m['frames']
        facts=dict(frames=num,steps=m['steps'],rate=m['rate'],x60=m['x60'],elapsed=m['wall'],cpu=m['process_cpu'],cpu_10k=m['process_cpu']*1e4/num,
             reset=m['reset'],startup=m['startup'],end=m['terminal'],terminal=m['endpoint'],reply_ms=m['reply_ms'],layout=self.layout,
             active_request_fraction=m['request_seconds']/m['wall'],wall_us=m['wall']*1e6/num,quit=self.exit['quit'])
        if self.a is None:return facts
        c=self.__call__
        must(np.array_equal(c('tick'),np.arange(num))and (np.diff(c('stamp'))>0).all()and (c('endstamp')>=c('stamp')).all(),'chronological')
        must(np.max(np.abs((c('endstamp')-c('stamp'))*1e6/self.frequency-c('total')))<1.e-5,'clock')
        keys=c('mask').astype('<i4')
        must(np.array_equal(keys,c('mask')) and ((keys>=0)&(keys<1<<18)&((keys&3)!=3)&((keys&12)!=12)).all(),'key range')
        if self.end['mode']in ('full','auto','learn'):
            must(np.array_equal(keys,np.fromfile(self.recording/'actions.bin','<i4')),'command tape mismatch')
        fixed=c('fixedNext')-c('fixed')
        unity=c('unityNext')-c('unity')
        delta=c('total')
        stats={k:distribution(c(k)) for k in ('total','observe','decide','record','agentTotal','unscaled','delta','endOverhead')}
        stats['outside']=distribution(delta-c('agentTotal'))
        stats['between']=distribution((c('stamp')[1:]-c('endstamp')[:-1])*1e6/self.frequency)
        stats['interval']=distribution(np.diff(c('stamp'))*1e6/self.frequency)
        stats['ingame_s']=float(c('delta').sum())
        stats['sim_time_ratio']=stats['ingame_s']/m['wall']
        facts['timing']=stats
        if self.layout['detail']:
            facts['slices']={k:distribution(c(k))for k in self.columns[30:46]if np.any(c(k)>0)}
            facts['gc']=dict(collections=int(c('gc0')[-1]-c('gc0')[0]),heap_peak=int(c('gcBytes').max()),mono_peak=int(c('monoBytes').max()))
        facts['checks']=dict(held_errors=count(c('held')!=keys),unread=count(c('sampled')!=262143),
            bind_errors=count(c('bind')!=c('unity')),gaps=count(unity!=1),physics={str(int(k)):int(n)for k,n in zip(*np.unique(fixed,return_counts=True))},
            fixed_steps=int(fixed.sum()),sensor_errors=count(c('readerr')!=0),
            game_time_errors=count(np.abs(c('delta')-c('speed')/60)>1e-5),proposed_diff=count((c('proposed')!=-1)&(c('proposed')!=keys)))
        facts['tape']=hashlib.sha256(keys.tobytes()).hexdigest()
        if self.spec['options'].get('tape')and self.spec['options']['tape']['bytes']==len(keys)*4:
            must(facts['tape']==self.spec['options']['tape']['sha'],'foreign tape')
        return facts
def paired(x,y):
    must(x.spec['case']==y.spec['case'],'different initial state')
    n=min(x.num,y.num)
    q={};tick=lambda v:v[:n]
    for k in KEYS+('unity','unityNext'):
        a=tick(x(k));b=tick(y(k))
        if k in ('unity','unityNext','bind'):
            a=a-x('unity')[0];b=b-y('unity')[0]
        q[k]=differences(a!=b)
    outcome={}
    total=np.zeros(n,dtype=bool)
    for g,group in GROUPS.items():
        if g=='random'and not (x.layout['random']and y.layout['random']):continue
        if g in ('position','combat','health','room','inventory')and not (x.layout['body']and y.layout['body']):continue
        if g=='physics':
            bad=tick(x('fixedNext')-x('fixed'))!=tick(y('fixedNext')-y('fixed'))
        else:bad=np.logical_or.reduce([tick(x(k))!=tick(y(k))for k in group])
        outcome[g]=differences(bad,0 if g in ('scaled','random')else 1)
        total|=bad
    finalkeys=['chapter','map','room','kills','bossKills','hp','damage','taken','skull','nextSkull','items','gold','bones','traits','tech']
    return dict(common=n,frames=[x.num,y.num],commands=q,groups=outcome,observations=differences(total),
           terminal_equal=x.end['terminal']==y.end['terminal'],endpoint={k:x.latest.get(k)==y.latest.get(k)for k in finalkeys})
def limits(path):
    units=Counter();peaks={};profiles=[];combined=[];fields=('system_disk','available','free','gpu_free')
    count0=0;windows=[];cpu_series=[]
    for row in readrows(path):
        peers=row['processes'];profiles.append(row)
        combined.append(sum(v['private']for v in peers.values()))
        for k,v in peers.items():
            units[k]=max(units[k],v['peak_private']);peaks[v['pid']]=max(peaks.get(v['pid'],0),v['cpu'])
            if 'trend'in v:windows.append(v['trend'])
        count0+=bool(row['pressure'])
        cpu_series.append(row['cpu'])
    must(profiles,'no samples')
    return dict(n=len(profiles),minimum={k:min(x[k]for x in profiles)for k in fields},
         page_start=profiles[0]['page_total'],page_end=profiles[-1]['page_total'],page_peak=max(x['page_total']for x in profiles),
         page_used_peak=max(x['page_used']for x in profiles),gpu_peak=max(x['gpu_used']for x in profiles),
         CPU_host_mean=statistics.mean(cpu_series),CPU_observed=sum(peaks.values()),peak_private=dict(units),
         sum_private_peak_observed=max(combined),pressure=count0,trend_peak=max(windows)if windows else None)
def result(d):
    safety=read(d/'safety.json');spec=read(d/'manifest.json')
    must(all(safety[k]for k in ('no_clients','save_unchanged','original_binaries_unchanged'))and not safety['faults'],'safety record')
    must(sha(d/'resources.jsonl')==safety['resources'],'resource record')
    metrics=read(d/'timing.json')
    return dict(label=d.name,case=spec['options']['case'],mode=spec['options']['mode'],build=spec['options']['build'],slots=spec['options']['slots'],
        rate=metrics['rate'],x60=metrics['realtime'],frames=metrics['frames'],wall=safety['elapsed'],cold_rate=metrics['frames']/safety['elapsed'],
        resource=limits(d/'resources.jsonl'),content=[Trace(d/('slot%02d'%row['slot']),i).facts()for row in metrics['records']for i,m in enumerate(row['records'])])
if __name__=='__main__':
    e=envroot=Path(os.environ['SKUL_EVIDENCE'])
    for tag in sys.argv[1:]:
        data=result(e/'实验'/tag)
        z=data['content'][0]
        print(tag,len(data['content']),round(data['rate'],1),round(data['cold_rate'],1),z.get('checks','raw'))
