"""Bounded stand-alone player compatibility tests, separate from engine-only experiments."""
from player_build import *
from real_capacity import Pool, ENV_KEYS, allowance
from capacity import survey
from evidence import readrows

def binding():
    return {n:sha(here/n)for n in ['player_build.py','actor_study.py','actor_review.py','engine_run.py','resources.py','capacity.py',
         'real_capacity.py','early_warning.py','support/ActorReceipt.cs.in','support/CallbackWatch.cs.in']}

def enroll(tag,build,scope,until,prior=None):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB');folder,b=recheck(build)
    must(time.time()<until<=time.time()+86400,'time window')
    static=read(e/'核验/engine_era26.json')
    must(all(q['comparable']for q in static['result']['scenes'].values()),'raw conditions first')
    if scope=='smoke':
        must(not prior,'first intake')
        cells=[('tree',1800,1),('hero',1800,1)]
    else:
        earlier=e/'核验'/(slug(prior)+'.json');v=read(earlier)
        must(v['accepted']and v['scope']=='smoke'and v['program']==b['dll'],'smoke test')
        if scope=='workers':
            cells=[(c,n,w)for c,n,arms in [('tree',6000,(0,1,1,0)),('hero',12000,(1,0,0,1))]for w in arms]
        elif scope=='route':
            cells=[('castle',240000,1),('mirror',240000,1)]
        else:raise ValueError('scope')
    cases=read(e/'基准/design02.json')['cases']
    jobs=[dict(label=slug(f'{tag}_{j:02d}'),case=k,frames=n,workers=w,batch=360,initial=cases[k])for j,(k,n,w)in enumerate(cells)]
    must(all(not(e/'实验'/x['label']).exists() for x in jobs),'unissued')
    save(e/'work'/(slug(tag)+'.json'),dict(at=stamp(),until=until,scope=scope,program=b['dll'],build=build,player=b['player'],
          material=sha(folder/'manifest.json'),controller=sha(e/'基准/controller.json'),design=sha(e/'基准/design02.json'),
          study=sha(e/'核验/engine_era26.json'),code=binding(),allocation=jobs,
          previous=sha(earlier)if prior else None,guard=dataclasses.asdict(Guard()),
          purpose='First integration of the unchanged stand-alone decision player. Only headless copies and fresh engineering profiles. All inputs from the same in-game player. No user save, AI training, intervention by the operator, formal outcome trial or claim that a quicker defeat measures game speed.'))
    print('ENROLLED',tag,len(jobs),sum(v['frames']for v in jobs))

class PlayerClient(Game):
    def environment(self):
        env=super().environment()
        folder,meta=recheck(self.options.build)
        labels={}
        for k,v in list(env.items()):
            if not k.startswith('PILOT_')or not isinstance(v,str)or not v.endswith('.json'):continue
            f=Path(v)
            if not f.is_absolute():continue
            must(f.parent==self.h.ref/'models'and f.is_file(),'known model role')
            path=folder/'models'/f.name
            must(sha(path)==meta['scope']['models/'+f.name]==sha(f),'identical historical model')
            env[k]=str(path);labels[k]=sha(path)
        must(len(labels)==12 and env['PILOT_ABLATION']=='full'and env['PILOT_EVIDENCE_ONLY']=='yes'and
             env['LAB_MODE']=='auto'and 'PILOT_NATIVE'not in env and 'LAB_TAPE'not in env,'scope')
        save(self.out/'actor-config.json',dict(models=labels,player=meta['player'],models_folder=meta['input'],
              control='local actor',current_save=False,ablation='full',application=meta['dll']))
        return env

def open_study(tag,i):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    p=e/'work'/(slug(tag)+'.json');s=read(p);r=s['allocation'][i];path,receipt=recheck(s['build'])
    must(s['material']==sha(path/'manifest.json')and receipt['dll']==s['program']and s['code']==binding()and
        s['design']==sha(e/'基准/design02.json')and r['initial']==read(e/'基准/design02.json')['cases'][r['case']]and
        s['controller']==sha(e/'基准/controller.json')and s['guard']==dataclasses.asdict(Guard()),'identity')
    return d,e,p,s,r,e/'work'/(tag+'-receipts')
def idle(tag,i):
    d,e,p,s,r,book=open_study(tag,i);w=envroot('SKUL_REGISTER')
    must(time.time()<s['until']and all(not(f/'STOP').exists()for f in (d,e,w))and
        sha(w/'studies/nncontrast01/STOP')==read(e/'基准/controller.json')['legacy_stop']and
        not any((b.info['name']or'').casefold()=='skul.exe'for b in psutil.process_iter(['name']))and
        not any(k in os.environ for k in ENV_KEYS)and not(e/'实验'/r['label']).exists(),'stop, in use or capacity')
    return d,e,p,s,r,book
def screen(tag,i):
    d,e,p,s,r,book=idle(tag,i);guard=Guard()
    forecast=needed_disk(r['frames'],1,1,1);windows=[];base=None
    for _ in range(3):
        idle(tag,i)
        points=[v['facts']for v in survey(d,e,8,.35,guard)['readings']]
        if base is None:base=points[0]['page_total']
        decisions=[allowance(guard,x,[],1,2752,forecast,e.drive[0])for x in points]
        margin=[x['available']for x in points]
        good=max(margin)-min(margin)<=384 and all(x['page_total']==base for x in points)and not any(r['causes']for r in decisions)
        windows.append(dict(at=stamp(),valid=good,values=points,limits=decisions))
    return dict(windows=windows,permitted=all(r['valid']for r in windows),page=base,study=sha(p),index=i,estimate=forecast)
def one_game(tag,i):
    d,e,p,s,r,book=idle(tag,i)
    intake=book/(r['label']+'.entry.json');entry=read(intake)
    must(entry['study']==sha(p)and entry['index']==i and entry['permitted'],'admission')
    opt=argparse.Namespace(label=r['label'],case=r['case'],mode='auto',frames=r['frames'],threads=r['workers'],batch=r['batch'],
        slots=1,repeats=1,build=s['build'],extra=dict(LAB_ACTOR_RECEIPT='1',LAB_CALLBACKS='1'),
        tape=None,timeout=1800,emit=False,panel=None,envelope=None)
    validate_options(opt)
    c=Pool(r['label'],1,Guard());c.until=s['until'];c.disk_forecast=entry['estimate'];c.extra=2752
    save(c.out/'manifest.json',dict(controller=s['controller'],study=sha(p),intake=sha(intake),program=s['program'],
        case=r['initial'],options=vars(opt),driver=sha(Path(__file__))))
    try:
        c.open();must(c.base_page==entry['page'],'paging')
        folder=c.out/'slot01';folder.mkdir();save(folder/'start.json',r['initial']['wallet'])
        game=PlayerClient(c,1,folder,opt)
        start=time.perf_counter()
        try:
            game.launch();must(game.binary==s['program'],'controller version')
            rec=episode(game,folder,0)
        finally:status=game.close()
        must(not status['forced'] and not status['code']and not status['error'],'exit')
        save(c.out/'timing.json',dict(wall=time.perf_counter()-start,frames=rec['frames'],at=stamp(),record=rec))
    finally:c.close()
    must(not c.halted.is_set(),'safety stop')

def execute(tag):
    from actor_review import audit
    d,e,p,s,r,book=idle(tag,0);book.mkdir()
    save(book/'protocol.json',dict(issued=stamp(),study=sha(p),launcher=sha(Path(__file__))))
    for i,r in enumerate(s['allocation']):
        k=r['label'];intake=screen(tag,i);save(book/(k+'.entry.json'),intake)
        if not intake['permitted']:print('HELD',i,k,flush=True);return
        print('START',i,k,stamp(),flush=True)
        start=time.perf_counter()
        z=subprocess.run([sys.executable,'-B','-u',str(here/'actor_study.py'),'child',tag,str(i)],
            capture_output=True,cwd=here,creationflags=subprocess.CREATE_NO_WINDOW)
        (book/(k+'.out')).write_bytes(z.stdout+z.stderr)
        h=e/'实验'/k
        save(book/(k+'.json'),dict(at=stamp(),elapsed=time.perf_counter()-start,code=z.returncode,study=sha(p),
               hashes={u:sha(h/u)for u in ('manifest.json','timing.json','safety.json','preflight.json')if(h/u).exists()}))
        if z.returncode:print('INCOMPLETE',i,k,(z.stdout+z.stderr)[-440:].decode('utf8','replace'),flush=True);return
        v=audit(tag,i);save(book/(k+'.verified.json'),v)
        print('PASS',i,k,v['actual'],v['terminal'],round(v['active_hz'],1),v['progress']['room'],v['workers'],flush=True)
    print('PASS COMPLETE',tag,len(s['allocation']),stamp(),flush=True)
if __name__=='__main__':
    if sys.argv[1]=='child':one_game(sys.argv[2],int(sys.argv[3]))
    else:execute(sys.argv[1])
