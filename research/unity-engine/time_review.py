"""Separate wall time, logic time, fixed callbacks, controller time, RNG and input."""
import csv
from collections import Counter
from fidelity import *
from engine_run import envroot,save,slug,stamp
def table(path):
    if not path.exists():return {}
    with path.open(encoding='utf-8-sig')as f:
        vals=list(csv.DictReader(f,delimiter='\t'))
    must(len(vals)==1,'counter rows')
    return {k:int(v)if v.lstrip('-').isdigit()else v for k,v in vals[0].items()}

def discontinuities(a):
    c=a
    fixed=c('fixedNext')-c('fixed')
    changes=np.r_[c('speed')[1:]!=c('speed')[:-1],False]
    near=np.maximum(changes,np.r_[False,changes[:-1]])
    diff=fixed!=1
    return dict(steps=int(fixed.sum()),none=int(sum(fixed==0)),multiple=int(sum(fixed>1)),
         extra=int(np.maximum(fixed-1,0).sum()),step_changes=int(changes.sum()),affected_near_change=int(np.sum(near&diff)),
         affected_outside=int(np.sum(~near&diff)),adjusted_dt=count(np.abs(c('fixedDt')-c('speed')/60)>1e-5),
         first=np.nonzero(diff)[0].astype(int).tolist()[:10])
def launch_record(a):
    slot=a.slot
    f=a.facts();q=f['checks']
    must(not any(q[k]for k in ('gaps','held_errors','unread','bind_errors','sensor_errors')),'incomplete control '+str(slot.parent.name))
    opts=a.spec['options'];extra=opts['extra']
    gated=extra.get('LAB_NO_CAPTURE')=='1'
    if not gated:must(q['game_time_errors']==0,'unexpected time change '+str(slot))
    clock=table(slot/'time-000.tsv');domain=table(slot/'domain-000.tsv')
    mode=extra.get('LAB_CLOCK','wall')
    if clock:must(clock['domain']==mode and clock['frames']==a.num,'clock counters')
    if domain:must(domain['managed']==(83 if mode=='simulation'else 0),'scope')
    active=(slot/'entry-clock-000.txt')
    readback=[int(t)for t in active.read_text(encoding='utf-8-sig').split()]if active.exists()else []
    if readback:
        delay=int(extra.get('LAB_SETTLE_AT',0))
        must(readback[0]==(0 if gated and delay==0 else 60),'capture mode readback')
        if delay:
            released=list(map(int,(slot/'release-000.txt').read_text(encoding='utf-8-sig').split()))
            must(gated and released==[delay,int(a('unity')[delay]),0],'delayed boundary')
            readback.extend(released)
        must(readback[3]==int(extra.get('LAB_RENDER',1)),'render cadence')
    if opts['mode']=='auto':
        tapetest(a,slot/'actions.bin')
    def select(names):
        return {k:float(a(k).sum())for k in names if k in a.at}
    env=select(['delta','unscaled','globalDt'])
    env['nominal']=a.num/60
    if 'globalDt'in a.at:
        # The chronometer may be zero during pauses. Do not force it to equal wall time.
        env['global_outside_delta']=count(np.abs(a('globalDt')-a('delta'))>1e-5)
    p=f['timing']['interval']
    firsts={}
    for k in ('room','kills','bosses','damage','taken','bone','gold','enemy'):
        a0=a(k);different=np.nonzero(a0!=a0[0])[0]
        firsts[k]=int(different[0])if len(different)else None
    order=[];y=a('room')
    for j in np.flatnonzero(np.r_[True,y[1:]!=y[:-1]]):
        order.append([int(j),int(y[j])])
    return dict(tag=slot.parent.name,case=opts['case'],action_mode=opts['mode'],clock=clock,domain=domain,
          step=discontinuities(a),seconds=env,readback=readback,checks=q,frames=a.num,wall=f['elapsed'],hz=f['rate'],nominal=f['x60'],
          tape=f['tape'],logic_rate=env['delta']/f['elapsed'],p95_us=p['p95'],p99_us=p['p99'],
          terminal=f['end'],room_changes=order,firsts=firsts,endpoint={k:a.latest.get(k) for k in
          ('hp','damage','taken','bossKills','kills','chapter','room','map','playSeconds','actionType','outcome','skull','items')})

def intrinsic(a,b):
    pairs=endogenous(a,b)
    n=pairs['common']
    must(a.layout['random']and b.layout['random'],'RNG not recorded')
    signed={}
    def diff(field):
        x=a(field)[:n]-b(field)[:n]
        return dict(**differences(x!=0),absolute=float(np.abs(x).mean()),last=float(x[-1]))
    for k in ('damage','hp','taken','gold','bone','kills','bosses','px','py','vx','vy','room','enemy','bullets','speed','delta','globalDt','proposed'):
        if k in a.at and k in b.at:signed[k]=diff(k)
    return dict(common=n,coverage=pairs['coverage'],terminal=pairs['terminal_equal'],first=pairs['observations']['first'],
         groups=pairs['groups'],end=pairs['endpoint'],offsets=signed)

def report(tag,protocols):
    root=envroot('SKUL_EVIDENCE')
    plan=[(key,read(root/'work'/(slug(key)+'.json')))for key in protocols]
    launches={};pairs={};original={}
    for key,spec in plan:
        for job in spec['jobs']:
            name=slug(job[0]);slot=root/'实验'/name/'slot01';a=Trace(slot)
            safe=read(slot.parent/'safety.json')
            must(not safe['faults']and safe['save_unchanged']and safe['original_binaries_unchanged'],'quarantined')
            record=launch_record(a);launches[name]=record
            if '--tape' in job:
                key0=job[job.index('--tape')+1];must(key0.startswith('@runs/'),'external path')
                tape=root/'实验'/key0[6:];tapetest(a,tape)
                ref=tape.parent.parent.name
                if (tape.parent/'meter-000.f64').exists()and ref!=name:
                    b=Trace(tape.parent)
                    if b.layout['random']:pairs[ref+'~'+name]=intrinsic(b,a)
                if ref in original:
                    b=Trace(root/'实验'/original[ref]/'slot01')
                    if b.layout['random']and a.layout['random']:pairs[original[ref]+'~'+name]=intrinsic(b,a)
                else:original[ref]=name
            first=record['firsts']
            print(name,a.num,round(record['hz'],1),[int(record['seconds'].get(k,0)*100)/100 for k in ('delta','globalDt','unscaled')],
                  first['room'],first['damage'],record['endpoint']['room'],round(record['endpoint']['damage']or 0,1))
    out=root/'核验'/slug(tag);out.mkdir()
    save(out/'trajectories.json',launches);save(out/'contrasts.json',pairs)
    save(out/'sources.json',dict(utc=stamp(),report=sha(Path(__file__)),presets={k:sha(root/'work'/(k+'.json'))for k,_ in plan}))
    print('PASS timing',len(launches),len(pairs))

if __name__=='__main__':report(sys.argv[1],sys.argv[2:])
