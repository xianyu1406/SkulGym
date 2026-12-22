"""Link the historical launch, safety and binary fingerprints to exact local sources."""
from engine_run import *
import zipfile,csv
from collections import Counter,defaultdict

def check(label,output,full=False):
    e=envroot('SKUL_EVIDENCE');d=envroot('SKUL_LAB')
    cfg=e/'基准';root=e/'成本'/slug(label)
    info=read(root/'summary.json');template=read(cfg/'controller.json')
    must(sha(root/'attempts.csv')==info['table'],'cost cut')
    refs=defaultdict(list)
    for file in (cfg/'测量器01').glob('*.py'):
        refs[sha(file)].append(file.relative_to(cfg).as_posix())
    versions={}
    for path in sorted(cfg.glob('driver*/manifest.json')):
        fund=read(path);pack=path.with_name('local-only.zip')
        must(sha(pack)==fund['archive'],'zip '+path.parent.name)
        with zipfile.ZipFile(pack)as z:
            must(set(z.namelist())==set(fund['files']),'local archive entries')
            for key,identifier in fund['files'].items():
                if not (key.endswith('.py')or key.endswith('.dll')or full):continue
                must(hashlib.sha256(z.read(key)).hexdigest()==identifier,'archived member changed')
                if key.endswith('.py')or key.endswith('.dll'):refs[identifier].append(path.parent.name+'/'+key)
        versions[path.parent.name]=fund['archive']
    master=cfg/'冻结控制器-stage9b.zip'
    must(sha(master)==template['zip'],'master archive')
    must(all(sha(d/'stage9b'/k)==v for k,v in template['files'].items()),'frozen engine-side controller')
    refs[template['files']['bin/SkulGym.dll']].append(master.name)
    programs=Counter();drivers=Counter();monitors=Counter();designs=Counter();trials=[];absent=Counter()
    supplements=Counter();registered=Counter();protected=0
    with (root/'attempts.csv').open(encoding='utf-8-sig',newline='')as f:
        for row in csv.DictReader(f):
            key=row['tag'];space=e/'实验'/slug(key)
            safe=read(space/'safety.json')
            must(sha(space/'safety.json')==row['safety']and safe['resources']==sha(space/'resources.jsonl'),'immutable receipts')
            must(safe['save_unchanged']and safe['original_binaries_unchanged']and safe['no_clients'],'unclosed')
            p=read(space/'preflight.json')if(space/'preflight.json').is_file()else {}
            if p:
                must(p['baseline']==template['identity'],'controller id')
                drivers[p['driver']]+=1;monitors[p['monitor']]+=1;designs[p['design']]+=1
            dll=[]
            for seat in sorted(space.glob('slot*/admission.json')):
                launcher=read(seat);programs[launcher['dll']]+=1
                dll.append(launcher['dll'])
            if p:
                for name in ('early_warning','envelope'):
                    if p.get(name):supplements[p[name]]+=1
                protected+=int('early_warning'in p)
                if p.get('extra_panel'):registered[p['extra_panel']]+=1
            for val in [p.get('driver'),p.get('monitor'),p.get('early_warning'),p.get('envelope'),*dll]:
                if val and val not in refs:absent[val]+=1
            trials.append(dict(label=key,driver=p.get('driver'),guard=p.get('monitor'),design=p.get('design'),
                     supplement=p.get('extra_panel'),programs=dll,safety=row['safety'],preflight=sha(space/'preflight.json')if p else None,
                     manifest=sha(space/'manifest.json')if(space/'manifest.json').exists()else None,active=safe['admissions'],status=row['status']))
    want={sha(k)for k in cfg.glob('design*.json')}
    must(all(k in want for k in designs),'unknown start design')
    trials_by_name={r['label']:r for r in trials}
    for r in trials:
        if r['supplement']:must(any(sha(p)==r['supplement'] for p in cfg.glob('*.panel.json')),'supplement')
    must(sum(v['active']for v in trials)==info['admitted']and len(trials_by_name)==len(trials)==info['closed'],'client totals')
    view={h:refs[h][0]for h in sorted(set(drivers)|set(monitors)|set(programs)|set(supplements))if h in refs}
    result=dict(created=stamp(),cut=label,summary=sha(root/'summary.json'),registry=sha(cfg/'controller.json'),
        archives=versions,controller=template['identity'],lookup=view,programs=programs,drivers=drivers,guards=monitors,
        designs=designs,auxiliary_checks=supplements,early_warning_count=protected,additional_panels=registered,
        unresolved=absent,rows=trials,verification=sha(Path(__file__)),level='all archive members'if full else 'all scripts and binaries')
    save(e/'核验'/(slug(output)+'.json'),result)
    print('linked',len(trials),info['admitted'],'clients',len(programs),'programs',len(drivers),'drivers',len(monitors),'guards','missing',len(absent))
    must(not absent,'unresolved version')
if __name__=='__main__':check(sys.argv[1],sys.argv[2],'--deep'in sys.argv[3:])
