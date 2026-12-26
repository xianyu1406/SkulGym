"""Original queue resumption. No player or model changes. Existing tickets are immutable."""
from pathlib import Path
import sys,os,json,hashlib,datetime,time,psutil,zipfile,shutil,statistics,collections
def path(key):
    p=Path(os.environ[key]).absolute()
    if p.resolve()!=p or not p.is_dir()or p==Path(p.anchor):raise ValueError(key)
    return p
W=path('SKUL_REGISTER')
E=path('SKUL_EVIDENCE')
D=path('SKUL_LAB')
ROOT=Path(__file__).resolve().parent
N=E.parent/'神经网络与决策'
A=N/'实机恢复26'
S=W/'studies/nncontrast01'
P=N/'证据/暂停记录/pause03'
ENGINE=D/'gym-engine/research/unity-engine'
sys.path.insert(0,str(W));sys.path.append(str(ENGINE))
import lanes
from nn_continue import checks,load
def must(ok,why):
    if not ok:raise ValueError(why)
def utc():return datetime.datetime.now(datetime.timezone.utc).isoformat()
def sha(p):
    with p.open('rb')as f:return hashlib.file_digest(f,'sha256').hexdigest()
def read(p):return json.loads(p.read_bytes())
def save(p,data):
    b=(json.dumps(data,ensure_ascii=False,sort_keys=True,indent=1,allow_nan=False)+'\n').encode()
    tmp=p.with_name(p.name+'.building')
    must(not p.exists(),'immutable '+p.name)
    with tmp.open('xb')as f:f.write(b)
    tmp.rename(p)
def check_idle():
    must(not any((v.info['name']or'').lower()=='skul.exe'for v in psutil.process_iter(['name'])),'game running')
    must(not (W/'STOP').exists()and not any((E/'STOP',D/'STOP')[i].exists()for i in range(2)),'hold')
    must(not list((W/'lanes/queue').glob('*.wait')),'pending launcher')
    for i in range(1,6):
        p=lanes.private(i)
        must(not(p.parent/'process.json').exists()and not list((p/'BepInEx/plugins').iterdir())and p==p.resolve(),'unavailable private path')
def registrations():
    spec=checks();db={k:load(k)for k in spec['tags']}
    must(len(spec['order'])==len({tuple(z)for z in spec['order']})==1100,'allocation')
    must(all(r['policy']==spec['program_sha']and r['limit']==1150000 and r['kind']=='evaluation'and
        not (d/'STOP').exists()for d,r in db.values()),'registration')
    return spec,db
def files():
    return {k:sha(W/k)for k in ('nn_grid.py','nn_design.py','nn_continue.py','lanes.py','experiment_run.py','admission.py','branch_test.py')}
def freeze():
    check_idle()
    spec,db=registrations();previous=read(P/'immediate.json')
    must(sha(S/'STOP')==previous['marker']==sha(P/'STOP.txt')and previous['assigned']==95,'pause identity')
    control=W/'stage9b';sys.path.insert(0,str(control))
    from pilot import audit,trial,client
    must(client.ROOT==control and sha(path('SKUL_HOME')/'Skul_Data/Managed/Assembly-CSharp.dll')==client.ASSEMBLY,'original version')
    mark=read(W/'instance/sandbox.json')['files'];cache=set()
    orig=path('SKUL_HOME')
    for i in range(1,6):
        root=lanes.private(i)
        for name,v in mark.items():
            f=root/name;stat=f.stat()
            must(f.resolve()==f and stat.st_size==v[0]and stat.st_mtime_ns==v[1]and not f.samefile(orig/name),'shared with installation or changed')
            key=(stat.st_dev,stat.st_ino)
            if key not in cache:must(sha(f)==v[2],'game content');cache.add(key)
    prior=[];ticketkeys=[];counts=collections.Counter()
    for pos,(tag,i) in enumerate(spec['order'],1):
        d,r=db[tag];name=r['jobs'][i]['name'];receipt=d/'receipts'/(name+'.json');ticket=d/'assigned'/name
        if pos>95:
            must(not ticket.exists()and not receipt.exists()and not(W/'runs'/name).exists(),'new position changed')
            continue
        must(previous['allocated'][name]==sha(ticket)and previous['receipts'][name]==sha(receipt),'receipt drift')
        ticketkeys.append(name)
        v=read(receipt);counts[v['status']]+=1
        must(v['registration']==sha(d/'registration.json')and v['name']==name and v['policy']==r['policy']and v['order']==i,'receipt')
        if v['status']=='user_stop':
            must(previous['unresolved']==name and tag=='nng1'and i==8,'one interrupted case')
            affected=(name,tag,i,d,r,v)
        elif v['verified']and v['status']in ('victory','death','stalled','limit'):
            prior.append(dict(name=name,arm=tag,case=i,frame=v['inputs'],elapsed=v['wall_seconds'],outcome=v['status'],receipt=sha(receipt)))
    must(len(prior)==93 and counts['user_stop']==1 and len(ticketkeys)==95,'previous denominators')
    name,tag,i,d,r,v=affected;directory=W/'runs'/name
    stop=read(directory/'result.json')
    must(stop['status']=='user_stop'and v['verified']and v['matched']==v['probes']>0 and stop['isolated']and
         all(stop['safety'][k]for k in ('removed','save_unchanged','game_exited'))and not read(directory/'latest.json')['stop'],'safe stop')
    must(json.loads(json.dumps(audit.scan(directory)))==read(directory/'audit.json'),'prior input audit')
    t=trial.receipt(directory,r['cases'][i],r['jobs'][i]['arm'])
    t.update(assigned_lane=v['assigned_lane'],order=i,registration=sha(d/'registration.json'))
    must(t==v and not(N/'证据'/tag/(name+'.zip')).exists(),'non-terminal')
    subset={item.relative_to(W).as_posix():sha(item)for item in directory.rglob('*')if item.is_file()}
    for file in [d/'receipts'/(name+'.json'),d/'assigned'/name,W/'profiles'/('controlled-'+name+'.json'),*(W/(name+j)for j in ('.err','.log','.stop')),*(S/k for k in ('STOP','STOP3','STOP4','STOP5')),*d.glob('attempt_costs/'+name+'-*.json')]:
        must(file.resolve()==file and file.is_relative_to(W),'outside controlled roots')
        subset[file.relative_to(W).as_posix()]=sha(file)
    must(sha(directory/'actions.bin')==v['tape']and sha(directory/'states.jsonl.gz')==v['trace'],'raw exposure')
    record=A/'pre-resume.zip'
    if not record.exists():
        with zipfile.ZipFile(record,'x',zipfile.ZIP_DEFLATED,compresslevel=3)as z:
            for key in sorted(subset):z.write(W/key,key)
            z.writestr('members.json',json.dumps(subset,sort_keys=True))
    with zipfile.ZipFile(record)as z:
        must(json.loads(z.read('members.json'))==subset and all(hashlib.sha256(z.read(k)).hexdigest()==v0 for k,v0 in subset.items()),'recovery archive')
    costs=[read(x)for d,_ in db.values()for x in sorted((d/'attempt_costs').glob('*.json'))]
    history=[json.loads(x)for x in (W/'lanes/admission.jsonl').read_bytes().splitlines() if x]
    history=[r for r in history if r['case'].split('-')[0]in db]
    save(A/'baseline.json',dict(at=utc(),sha=sha(S/'design.json'),policy=spec['program_sha'],reference=sha(P/'immediate.json'),
        raw=prior,allocated=previous['allocated'],receipts=previous['receipts'],count=counts,paused=name,slot=v['assigned_lane'],
        source=files(),case=v['case'],scenario=v['scenario'],members=subset,package=sha(record),game_files=len(mark),
        max_private=max(x['private_peak_observed']for x in costs),costs=costs,admissions=history,
        duty='User explicitly resumed the 11 x 100 deployment evaluation. No training, control changes or desktop. Preserve the former paused run outside the outcome ledger.'))
    print('FROZEN',len(ticketkeys),len(prior),counts,name,'slot',v['assigned_lane'],len(cache))
def restore():
    q=read(A/'baseline.json');spec,db=registrations();name=q['paused'];tag=name.split('-')[0];d,r=db[tag]
    archive=d/'paused'/(name+'-2');p=W/'runs'/name
    must(sha(A/'pre-resume.zip')==q['package']and q['source']==files(),'recovery evidence')
    must(not archive.exists()and not(A/'restored.json').exists(),'already restored')
    with lanes.mutex('resume-formal.lck'):
        check_idle()
        for k,h in q['members'].items():
            f=W/k;must(f.resolve()==f and f.is_relative_to(W)and sha(f)==h,'source or path change')
        must(p.resolve()==p and p.parent==W/'runs' and archive.resolve()==archive and archive.parent==d/'paused','scope')
        reloc=[(p,archive/name),(d/'receipts'/(name+'.json'),archive/'receipt.json')]
        for file in [W/'profiles'/('controlled-'+name+'.json'),*(W/(name+k)for k in ('.log','.err','.stop'))]:
            reloc.append((file,archive/file.name))
        for key in ('STOP3','STOP4','STOP5','STOP'):
            reloc.append((S/key,S/(key+'.pause03')))
        for a,b in reloc:
            must(a.exists()and a.resolve()==a and a.is_relative_to(W)and not b.exists()and b.resolve()==b and b.is_relative_to(W),'unsafe move')
        archive.mkdir()
        completed=[]
        try:
            for a,b in reloc:
                a.rename(b);completed.append((a,b))
                for k,h in q['members'].items():
                    f=W/k
                    if f==a or f.is_relative_to(a):must(sha(b/f.relative_to(a))==h,'moved bytes')
            must(sha(d/'assigned'/name)==q['allocated'][name],'original ticket')
            v=read(archive/'receipt.json')
            save(archive/'attempt.json',dict(status='user_stop',name=name,slot=q['slot'],tag=tag,index=v['order'],case=q['case'],scenario=q['scenario'],
                 attempt=2,frame=v['inputs'],seconds=v['wall_seconds'],registered=q['sha'],policy=q['policy'],package=q['package'],receipt=q['receipts'][name]))
            save(A/'restored.json',dict(time=utc(),old=sha(A/'baseline.json'),precommit=q['sha'],receipts=len(q['receipts']),unchanged_ticket=q['allocated'][name],attempt=sha(archive/'attempt.json')))
        except BaseException:
            for a,b in reversed(completed):
                if b.exists()and not a.exists():b.rename(a)
            raise
        print('RETAINED',name,'untouched 94 natural outcomes, no new job claimed')
if __name__=='__main__':
    if sys.argv[1]=='freeze':freeze()
    elif sys.argv[1]=='restore':restore()
    else:raise ValueError('unknown operation')
