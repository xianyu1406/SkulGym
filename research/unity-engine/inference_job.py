"""Compare a fixed C# forward pass and a blocked GPU kernel with full transfers.
Do not start this during a native game session. The controller uses no GPU.
"""
from engine_run import *
from scratch import algo
import csv
import numpy as np

def rates(p):
    rows={}
    with p.open('r',encoding='utf-8-sig',newline='')as f:
        for r in csv.DictReader(f,delimiter='\t'):
            v=float(r['us']);n=int(r['n'])
            must(math.isfinite(v)and v>0 and n>0,'timing')
            rows.setdefault(n,[]).append(v)
    return {n:{**summary(v),'us_per_row':statistics.median(v)/n}for n,v in rows.items()}

def task(tag,source):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    dest=e/'核验'/slug(tag);dest.mkdir()
    temp=d/'temp'/tag;temp.mkdir()
    (temp/'cache').mkdir()
    meter=ResourceMeter([d,e]);guard=Guard(device_start=1024)
    origin=time.perf_counter()
    try:
        time.sleep(.5)
        base=meter.sample(True);save(dest/'preflight.json',base)
        def poll(proc=None):
            # CPU percentage is a delta, so consecutive admission reads
            # need separate observation windows even on a fast machine.
            if proc is None:time.sleep(.4)
            s=meter.sample(force=proc is None)
            if proc is not None:
                try:s['probe']=one(proc)
                except psutil.NoSuchProcess:pass
            reasons=guard.reasons(s,([s['probe']['private']] if 'probe'in s else []),proc is None,base['page_total'])
            if any((x.info['name']or'').casefold()=='skul.exe'for x in psutil.process_iter(['name'])):reasons.append('game')
            if (e/'STOP').exists()or(d/'STOP').exists():reasons.append('stop')
            if proc is None and (s['gpu_load']is None or s['gpu_load']>35):reasons.append('gpu in use')
            with (dest/'resources.jsonl').open('a',encoding='utf8')as stream:stream.write(json.dumps(s)+'\n')
            must(not reasons,'device guard '+str(reasons))
        def monitored(kind,cmd,timeout=90):
            poll()
            job=PrivateJob();child=None
            try:
                with (dest/(kind+'.out')).open('xb')as out,(dest/(kind+'.err')).open('xb')as err:
                    child=subprocess.Popen(cmd,stdout=out,stderr=err,cwd=temp,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
                    job.attach(child)
                    proc=psutil.Process(child.pid)
                    started=time.perf_counter()
                    while child.poll()is None:
                        poll(proc)
                        must(time.perf_counter()-started<=timeout,'finite compute budget')
                        time.sleep(.12)
                    must(child.returncode==0,kind+' failed, see receipts')
            finally:
                job.close()
                if child and child.poll()is None:
                    with contextlib.suppress(OSError):child.terminate()
                    child.wait(timeout=6)
        poll()
        raw=e/'实验'/slug(source)
        marks=read(raw/'micro.json');file=raw/'slot01/experience.f32'
        f=d/'stage9b/models/forecast.json';cs=d/'stage9b/src/ForecastNet.cs'
        must(sha(f)==marks['controller']and sha(cs)==read(e/'基准/controller.json')['files']['src/ForecastNet.cs'],'model')
        a=algo.getmatrix(file)
        x,_,_,_=algo.extract(a);must(algo.digest(x)==marks['source_hash'][0],'sample provenance')
        n=min(len(x)//1024,16)*1024
        must(n>=1024,'not enough qualified samples')
        np.ascontiguousarray(x[:n],dtype='<f4').tofile(temp/'inputs.f32')
        net=algo.unpack(f)
        np.concatenate([net[j].ravel()for j in [1,0,3,2,5,4]]).astype('<f4').tofile(temp/'weights.f32')
        src=here/'inference'
        save(dest/'experiment.json',dict(samples=n,at=stamp(),source=source,observations=sha(file),inputs=sha(temp/'inputs.f32'),model=sha(f),
             code={q.name:sha(q) for q in (cs,src/'Timing.cs',src/'device.py',src/'forward.cu',Path(__file__))}))
        csc=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
        monitored('compiler',[str(csc),'/optimize+','/platform:x64','/out:'+str(temp/'reference.exe'),str(src/'Timing.cs'),str(cs)])
        monitored('host',[str(temp/'reference.exe'),str(temp/'weights.f32'),str(temp/'inputs.f32'),str(temp/'reference.f32'),str(dest/'host.tsv')])
        monitored('gpu',[sys.executable,'-B',str(src/'device.py'),str(temp),str(temp/'cache')])
        for name in ('compiler.log','device.tsv','device.json'):shutil.copyfile(temp/name,dest/name)
        y=np.fromfile(temp/'reference.f32',dtype='<f4');s=np.fromfile(temp/'cuda.f32',dtype='<f4')
        must(y.size==s.size==n*4 and np.isfinite(y).all()and np.isfinite(s).all(),'output')
        delta=np.abs(y-s);host=rates(dest/'host.tsv');gpu=rates(dest/'device.tsv')
        must(set(host)==set(gpu)=={1<<k for k in range(11)},'incomplete grid')
        summary0=dict(host_us=host,gpu_us=gpu,observations=n,values=int(y.size),different=int((delta!=0).sum()),
               maximum=float(delta.max()),mean=float(delta.mean()),changes_at_half=int(((y>=.5)!=(s>=.5)).sum()),
               speed={k:host[k]['median']/gpu[k]['median']for k in host},consumed=time.perf_counter()-origin,
               frozen=(marks['controller']==sha(f)),verdict='standalone only')
        save(dest/'result.json',summary0)
        print('PASS measured',tag,n,'different',summary0['different'],'max',summary0['maximum'])
        for n in host:print(n,round(host[n]['median'],2),round(gpu[n]['median'],2),round(summary0['speed'][n],3))
    except Exception:
        save(dest/'failure.json',dict(seconds=time.perf_counter()-origin,trace=traceback.format_exc()[-1400:]));raise
    finally:meter.close()

if __name__=='__main__':task(*sys.argv[1:3])
