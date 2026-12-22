"""Explicit finite protocol lists, with no automatic retries or persistent service."""
from pathlib import Path
import os,json,sys,time,hashlib,subprocess,datetime
from engine_run import slug,save,sha,stamp,must
import psutil
def run(table):
    d=Path(os.environ['SKUL_LAB']);e=Path(os.environ['SKUL_EVIDENCE'])
    root=e/'work';p=root/(slug(table)+'.json')
    spec=json.loads(p.read_bytes());jobs=spec['jobs'];tool=Path(__file__).parent/'engine_run.py'
    must(0<len(jobs)<=150 and len({x[0]for x in jobs})==len(jobs),'job set')
    must(spec['driver']==sha(tool)and spec['guard']==sha(tool.parent/'resources.py'),'reviewed dispatch')
    capacity=tool.parent/'capacity.py'
    guard2=spec.get('capacity',sha(capacity))
    must(guard2==sha(capacity),'admission revision')
    guards={name:sha(tool.parent/name)for name in ('early_warning.py','envelope.py')}
    receipts=root/(table+'-receipts');receipts.mkdir(exist_ok=False)
    save(receipts/'protocol.json',dict(start=stamp(),protocol=sha(p),suite=sha(Path(__file__)),driver=sha(tool),capacity=guard2,additional=guards))
    for idx,row in enumerate(jobs):
        tag=slug(row[0]);must(not (e/'实验'/tag).exists(),'existing launch '+tag)
        if (e/'STOP').exists() or (d/'STOP').exists() or time.time()>spec['until']:
            print('HOLD',idx,'end or stop',flush=True);return
        args=[s.replace('@runs/',str(e/'实验')+os.sep)for s in row]
        must(sha(tool)==spec['driver']and spec['guard']==sha(tool.parent/'resources.py'),'version changed')
        must(sha(capacity)==guard2,'admission revision changed')
        must(all(sha(tool.parent/name)==v for name,v in guards.items()),'additional safeguard revision changed')
        if 'versions'in spec:
            build=slug(row[row.index('--build')+1])
            must(sha(d/'builds'/build/'bin/SkulGym.dll')==spec['versions'][build],'binary mismatch')
        if 'design'in spec:must(sha(e/'基准/design02.json')==spec['design'],'study conditions')
        if spec.get('panel'):
            q=slug(spec['panel'])
            must(row[row.index('--panel')+1]==q and sha(e/'基准'/(q+'.panel.json'))==spec['extra_design'],'additional conditions')
        if 'blocks'in spec:
            case=spec['blocks'][idx//4]
            must(case['case']==row[row.index('--case')+1]and sha(Path(args[args.index('--tape')+1]))==case['sha'],'tape changed')
        print('START',idx,tag,stamp(),flush=True)
        t=time.perf_counter();cpu=time.process_time()
        with (receipts/(tag+'.out')).open('xb')as out,(receipts/(tag+'.err')).open('xb')as err:
            q=subprocess.run([sys.executable,'-B','-u',str(tool),*args],stdout=out,stderr=err,creationflags=subprocess.CREATE_NO_WINDOW)
        m=e/'实验'/tag
        r=dict(label=tag,exit=q.returncode,wall=time.perf_counter()-t,launcher_cpu=time.process_time()-cpu,at=stamp(),
               hashes={k:sha(m/k)for k in ('safety.json','timing.json','manifest.json','preflight.json')if(m/k).exists()})
        save(receipts/(tag+'.json'),r)
        if q.returncode!=0 or len(r['hashes'])!=4:
            print('INCOMPLETE',idx,tag,q.returncode,(receipts/(tag+'.err')).read_text(encoding='utf8',errors='replace')[-500:],flush=True)
            return
        metrics=json.loads((m/'timing.json').read_bytes())
        safety=json.loads((m/'safety.json').read_bytes())
        must(all(safety[k]for k in ['no_clients','save_unchanged','original_binaries_unchanged'])and not safety['faults'],'unsafe')
        print('PASS',idx,tag,metrics['frames'],round(metrics['rate'],2),round(r['wall'],2),flush=True)
    print('PASS COMPLETE',table,len(jobs),stamp(),flush=True)
if __name__=='__main__':run(sys.argv[1])
