"""Test a natural episode boundary without touching any game or policy field.
The host stops requesting more inputs when the predeclared *observation* is reached.
A cold pair uses two clean process lifetimes with separate jobs and receipts.
"""
from engine_run import *
from capacity import needed_disk
from async_wait_plan import arm

class Boundary:
    def __init__(self,mode,limit):
        must(mode in ('open','settled','cold'),'condition')
        self.mode=mode;self.limit=limit;self.trigger=None;self.end=None;self.quiet=0
    def observe(self,s):
        t=s['frame']
        if self.trigger is None and s['room']>=3 and s['dialogue']and s.get('map'):
            self.trigger=dict(index=t,room=s['room'],chapter=s['chapter'],dialogue=s.get('dialogueName'),
                              blocked=s['blocked'],hp=s['hp'])
        if self.trigger is not None:
            clear=not(s['dialogue']or s['blocked'])and s.get('map')and s.get('hp',0)>0
            self.quiet=self.quiet+1 if clear else 0
            if self.mode!='settled'or self.quiet>=2:
                self.end=t
                return True
        return False

class ObserveReply:
    def __init__(self,conn,settings,boundary):
        self.client=conn;self.opt=settings;self.test=boundary
    def call(self,verb,**kwargs):
        result=self.client.call(verb,**kwargs)
        if verb=='auto':
            state=result['state']
            if self.test.observe(state):
                # Limit the controller's outer loop only, after a complete response.
                self.opt.frames=state['frame']
        return result

def plan(label,until,build='polling03'):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    must(time.time()<until<=time.time()+86400,'window')
    variants=['open','settled','cold'];schedule=[]
    for row in range(3):
        for j,mode in enumerate(variants[row:]+variants[:row]):
            name=slug(f'{label}_{row}_{j}')
            schedule.append(dict(name=name,mode=mode,source=name+'_prefix'if mode=='cold'else name))
    config=dict(program=slug(build),version=sha(d/'builds'/build/'bin/SkulGym.dll'),extra=arm('required'),
       basis=sha(e/'基准/design02.json'),actor=sha(e/'基准/controller.json'),case='castle',scan_interval=48,
       prefix_limit=24000,second_limit=28800,schedule=schedule,issued=stamp(),until=until,
       sources={k:sha(here/k)for k in ['boundary_probe.py','engine_run.py','early_warning.py','capacity.py','resources.py','session_health.py','envelope.py']},
       purpose='Three independent groups per arm. Natural first open dialogue observed from room 3 every 48 inputs, or two post-close replies with usable map and no block. Reuse process or cold replacement after open boundary. Hold subsequent full trajectory for up to 28800 controls even when exposure changes. Report log exceptions, prolonged blocked/no dialogue, early end, input history, refusal, cost and failed trigger separately. No altered action or forced UI operation.')
    save(e/'work'/(slug(label)+'.json'),config)
    print('FROZEN',label,len(schedule),'pairs')
def client(spec,job,name,roles):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    must(time.time()<spec['until']and sha(e/'基准/controller.json')==spec['actor']and sha(e/'基准/design02.json')==spec['basis'],'original conditions')
    must(all(sha(here/k)==v for k,v in spec['sources'].items()),'tool changed')
    must(sha(d/'builds'/spec['program']/'bin/SkulGym.dll')==spec['version'],'build')
    opts=argparse.Namespace(label=slug(name),case=spec['case'],mode='auto',frames=spec['second_limit'],batch=960,
        threads=1,slots=1,repeats=len(roles),timeout=240,emit=False,extra=spec['extra'],build=spec['program'],tape=None,panel=None,envelope=None)
    validate_options(opts)
    h=Controller(opts.label);g=None
    try:
        place=h.out/'slot01';place.mkdir();registered=h.spec['cases'][opts.case]
        save(place/'start.json',registered['wallet'])
        save(h.out/'manifest.json',dict(start=stamp(),options=vars(opts),case=registered,driver=sha(here/'engine_run.py'),
             code=sha(Path(__file__)),roles=roles,group=job))
        h.disk_forecast=needed_disk(max(opts.frames,spec['prefix_limit']),spec['scan_interval'],len(roles),1)
        h.open();g=Game(h,1,place,opts);g.launch();rows=[]
        for i,role in enumerate(roles):
            h.protect()
            opts.frames=spec['prefix_limit']if role=='prefix'else spec['second_limit']
            opts.batch=spec['scan_interval']if role=='prefix'else 960
            original=g.conn
            boundary=Boundary(job['mode'],spec['prefix_limit'])
            if role=='prefix':g.conn=ObserveReply(original,opts,boundary)
            try:msg=episode(g,place,i)
            finally:g.conn=original
            rows.append(msg)
            if role=='prefix':
                save(place/'boundary.json',dict(trigger=boundary.trigger,selected_at=boundary.end,quiet_replies=boundary.quiet,
                     actual=msg['frames'],observations_every=opts.batch,hit=boundary.end==msg['frames']))
        closed=g.close();g=None
        must(closed['code']==0 and not closed['forced']and not closed['error'],'exit')
        for i,item in enumerate(rows):
            folder=place/('sample-%03d'%i)
            must(folder.is_dir()and folder.resolve()==folder and (folder/'actions.bin').stat().st_size==4*item['frames']and
                 read(folder/'latency.json')['frames']==item['frames'],'command archive')
            save(place/('e%03d'%i)/'evidence.json',dict(files={z.name:sha(z)for z in folder.iterdir()if z.is_file()}))
        n=sum(s['frames']for s in rows);elapsed=rows[-1]['monotone_end']-rows[0]['monotone_begin']
        save(h.out/'timing.json',dict(records=[dict(slot=1,records=rows,wall=elapsed)],frames=n,interval=elapsed,
              rate=n/elapsed,realtime=n/60/elapsed,at=stamp()))
    except BaseException as exc:
        save(h.out/'failure.json',dict(at=stamp(),message=str(exc)[:220],details=traceback.format_exc()[-1000:]))
        h.halt('probe '+type(exc).__name__)
        raise
    finally:
        try:
            if g:g.close()
        finally:h.close()
    must(not h.halted.is_set(),'guard fault')

def run(key):
    e=envroot('SKUL_EVIDENCE');file=e/'work'/(slug(key)+'.json');spec=read(file)
    receipts=e/'work'/(key+'-receipts');receipts.mkdir()
    save(receipts/'study.json',dict(source=sha(file),start=stamp()))
    for i,item in enumerate(spec['schedule']):
        jobs=[(item['name'],['prefix','measure'])]if item['mode']!='cold'else [(item['source'],['prefix']),(item['name'],['measure'])]
        for label,roles in jobs:
            print('START',i,item['mode'],label,stamp(),flush=True)
            client(spec,item,label,roles)
            home=e/'实验'/label
            check=read(home/'safety.json')
            must(check['no_clients']and not check['faults']and check['save_unchanged']and check['original_binaries_unchanged'],'closed')
            timing=read(home/'timing.json')
            save(receipts/(label+'.json'),dict(safety=sha(home/'safety.json'),timing=sha(home/'timing.json'),config=sha(home/'manifest.json')))
            print('PASS',label,timing['frames'],[r['terminal']for r in timing['records'][0]['records']],flush=True)
    print('PASS COMPLETE',key,len(spec['schedule']),'groups')
if __name__=='__main__':
    if sys.argv[1]=='plan':plan(sys.argv[2],float(sys.argv[3]))
    else:run(sys.argv[1])
