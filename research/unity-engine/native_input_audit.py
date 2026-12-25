"""Read controls independently of the player sensor in new, local blank slots.
Only the requested observation overlay can run. No original campaign is read.
"""
from engine_run import *
from native_point import stage,Native
import numpy as np,gzip
from collections import Counter

COLUMNS='tick frame next command player_before player_after bound sampled held pressed released sensor_held sensor_pressed sensor_sampled'.split()
FULL=(1<<18)-1

def alignment(raw,end):
    mat={k:raw[:,j]for j,k in enumerate(COLUMNS)}
    n=len(raw)
    must(n>0 and np.array_equal(mat['tick'],np.arange(n)),'rows missing')
    must(set(np.unique(raw[:,4:6])).issubset({0,1}),'presence flag')
    issued=mat['command'];direct=mat['held']
    valid=(mat['sampled']==FULL)&(mat['bound']==mat['frame'])
    sensors={k:np.r_[mat['sensor_'+k][1:],int(end[k])]for k in ('held','pressed','sampled')}
    has=sensors['sampled']==FULL
    absent=mat['player_after']==0
    transitions=np.diff(np.r_[False,absent,False].astype('i4'))
    windows=[]
    for begin,stop in zip(np.flatnonzero(transitions==1),np.flatnonzero(transitions==-1),strict=True):
        sl=slice(begin,stop)
        windows.append(dict(begin=int(begin),end=int(stop),intervals=int(stop-begin),
           commands=Counter(issued[sl].tolist()),observed=int(valid[sl].sum()),
           held_ok=int(np.count_nonzero((direct[sl]==issued[sl])&valid[sl])),
           nonzero=int(np.count_nonzero(issued[sl])),nonzero_confirmed=int(np.count_nonzero((issued[sl]!=0)&valid[sl]&(direct[sl]==issued[sl]))),
           visible_sensor=int(has[sl].sum())))
    return dict(n=n,without_player=int(absent.sum()),sensor_missing=int((~has).sum()),miss_while_present=int(np.count_nonzero(~has&~absent)),
          native_missing=int((~valid).sum()),wrong_direct=int(np.count_nonzero(valid&(direct!=issued))),
          inferred_wrong_without_sensor=int(np.count_nonzero(~has&(sensors['held']!=issued))),
          prior_mismatch=int(np.count_nonzero((mat['player_after'][:-1]!=mat['player_before'][1:]))),
          telemetry_mismatch=int(np.count_nonzero(has&((sensors['held']!=direct)|(sensors['pressed']!=mat['pressed'])))),
          skipped_updates=int(np.count_nonzero(mat['next']!=mat['frame']+1)),boundary_drift=int(np.count_nonzero(mat['next'][:-1]!=mat['frame'][1:])),
          intervals=windows)
def inspect(label):
    e=envroot('SKUL_EVIDENCE');site=e/'实验'/slug(label);h=site/'slot01'
    current=read(site/'safety.json');meta=read(site/'checkpoint.json')
    must(current['save_unchanged']and current['original_binaries_unchanged']and current['no_clients']and not current['faults'],'safety')
    end=read(h/'latest.json');raw=h/'input-raw.i32'
    data=np.fromfile(raw,dtype='<i4').reshape(-1,len(COLUMNS))
    must(len(data)==meta['frames']==end['frame'],'control extent')
    script=np.fromfile(h/'actions.bin',dtype='<i4')
    must(np.array_equal(script,data[:,3]),'input file mismatch')
    keys=read(h/'planmeta.json')['columns'].split()
    with gzip.open(h/'ledger.bin.gz','rb')as stream:
        ledger=np.frombuffer(stream.read(),dtype='<f4').reshape(-1,len(keys))
    for name,col in [('frame',0),('sent',3),('held',11),('pressed',12),('sampled',13)]:
        must(np.array_equal(ledger[:,keys.index(name)],data[:,col]),'policy journal '+name)
    results=alignment(data,end)
    record=dict(tag=label,source=sha(Path(__file__)),raw=sha(raw),ledger=sha(h/'ledger.bin.gz'),assessment=results,training=False,
         limits='Binding is not gameplay effect. Recording does not repair earlier observations. Time spent by this observer cannot be subtracted from the old speed measurement.')
    save(e/'核验'/(slug(label)+'-binding.json'),record)
    print(label,results)
    must(not any(results[k]for k in ('native_missing','wrong_direct','telemetry_mismatch','skipped_updates','boundary_drift','prior_mismatch')),'direct control readback')
def run_one(plan,at):
    root=envroot('SKUL_EVIDENCE');lab=envroot('SKUL_LAB');file=root/'work'/(slug(plan)+'.json');v=read(file)
    must(0<=at<len(v['names'])and time.time()<v['until'],'finite assignment')
    for k,q in v['tools'].items():must(sha(here/k)==q,'code changed')
    b=slug(v['build']);name=slug(v['names'][at])
    must(sha(lab/'builds'/b/'bin/SkulGym.dll')==v['binary']and not(root/'实验'/name).exists(),'assignment and overlay')
    must(len(v['names'])<=3 and 24000<=v['frames']<=54000,'bounded observation')
    if at:
        must((root/'核验'/(v['names'][at-1]+'-binding.json')).exists(),'first receipt missing')
        prior=read(root/'核验'/(v['names'][at-1]+'-binding.json'))['assessment']
        must(not any(prior[k]for k in ['native_missing','wrong_direct','skipped_updates','telemetry_mismatch']),'earlier issue')
    h=Controller(name);g=None
    try:
        home=h.out/'slot01';home.mkdir();stage(home,None)
        opt=argparse.Namespace(mode='auto',build=b,threads=1,case='castle',slots=1,frames=v['frames'],repeats=1,tape=None,extra={})
        save(h.out/'manifest.json',dict(options=vars(opt),started=stamp(),kind='independent native input observer',allocation=sha(file),
           driver=sha(here/'engine_run.py'),code=sha(Path(__file__))))
        h.disk_forecast=512;h.open();g=Native(h,1,home,opt);g.launch()
        must(g.binary==v['binary']and g.current['isolated'],'private build')
        view=g.conn.call('inspect')['campaign'];must(view['kind']=='blank' and not view['continued'],'fresh campaign')
        save(home/'before.json',view)
        h.phase[1]='private-resume';s=g.conn.call('resume')['state']
        must(s['frame']==0 and s['traits']==view['witch']and not s.get('sensorError'),'entry')
        save(home/'entry.json',s);at_time=time.perf_counter();visits=[]
        while s['frame']<v['frames'] and not s['stop']and not s['outcome']:
            h.protect();prior=s['frame'];count=min(480,v['frames']-prior)
            s=g.conn.call('auto',frames=count)['state']
            must(prior<s['frame']<=prior+count and not s.get('sensorError')and not s.get('rookie'),'native progress')
            h.phase[1]='blank/'+s['chapter']+'/'+str(s['frame'])
            visits.append([s['frame'],s['chapter'],s['room'],s['map']])
            if time.perf_counter()-at_time>360:raise TimeoutError('observer')
        seconds=time.perf_counter()-at_time;save(home/'latest.json',s)
        status=g.close();g=None;must(status['code']==0 and not status['forced']and not status['error'],'closure')
        save(h.out/'checkpoint.json',dict(family='observation_only_v1',frames=s['frame'],seconds=seconds,
            terminal=s['outcome']or('stalled'if s['stop']else'bounded'),visits=visits))
    except BaseException as exc:
        h.halt('native audit '+type(exc).__name__)
        raise
    finally:
        try:
            if g:g.close()
        finally:h.close()
    inspect(name)
if __name__=='__main__':
    if sys.argv[1]=='inspect':inspect(sys.argv[2])
    elif sys.argv[1]=='run':run_one(sys.argv[2],int(sys.argv[3]))
