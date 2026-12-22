"""One finite, pre-inspected engineering series, with no retries.

All cases stop together on interruption, pressure, failure, incident, or
version drift. Only the approved private runner and finite subcommands run.
"""
from __future__ import annotations
from engine_run import *
from scratch import algo
SUBJECTS={'scratch':'micro.json','native_point':'checkpoint.json','branch_trial':'branches.json','native_replay':'checkpoint.json'}
def paths():
    return [here/name for name in ['trials.py','engine_run.py','prefix_gate.py','resources.py','capacity.py','scratch.py','native_point.py','native_replay.py','branch_trial.py','early_warning.py','envelope.py']]+[Path(algo.__file__)]
def request(key,jobs,until,question):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    slug(key)
    must(0<len(jobs)<=72 and len({r[1]for r in jobs})==len(jobs),'workload')
    must(time.time()<until<=time.time()+86400,'deadline')
    for job in jobs:
        must(job[0]in SUBJECTS and not(e/'实验'/slug(job[1])).exists(),'invalid stage')
        must(all(isinstance(i,str)and len(i)<2048 for i in job),'simple arguments')
    rec=dict(t0=stamp(),purpose=question,until=until,entries=jobs,sources={p.name:sha(p)for p in paths()},design=sha(e/'基准/design02.json'))
    save(e/'work'/(key+'.json'),rec)
    print('FROZEN',key,len(jobs))
def execute(key):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    work=e/'work';source=work/(slug(key)+'.json')
    req=read(source);jobs=req['entries']
    must(0<len(jobs)<=72,'count')
    evidence=work/(key+'-receipts');evidence.mkdir()
    save(evidence/'schedule.json',dict(start=stamp(),schedule=sha(source)))
    for n,row in enumerate(jobs):
        subject,tag=row[:2]
        must(subject in SUBJECTS and req['sources']=={p.name:sha(p)for p in paths()},'command or tool changed')
        must(not(e/'实验'/slug(tag)).exists()and sha(e/'基准/design02.json')==req['design'],'occupied label or version')
        must(time.time()<req['until']and not(d/'STOP').exists()and not(e/'STOP').exists(),'end of window')
        print('START',n,subject,tag,stamp(),flush=True)
        now=time.perf_counter()
        with (evidence/(tag+'.out')).open('xb')as out,(evidence/(tag+'.err')).open('xb')as err:
            p=subprocess.run([sys.executable,'-B','-u',str(here/(subject+'.py')),*row[1:]],stdout=out,stderr=err,
                        creationflags=subprocess.CREATE_NO_WINDOW|subprocess.BELOW_NORMAL_PRIORITY_CLASS)
        path=e/'实验'/tag
        record=dict(code=p.returncode,elapsed=time.perf_counter()-now,stop=stamp(),hashes={t:sha(path/t) for t in
               ('safety.json',SUBJECTS[subject],'manifest.json','preflight.json')if (path/t).is_file()})
        save(evidence/(tag+'.json'),record)
        if p.returncode or len(record['hashes'])!=4:
            print('INCOMPLETE',tag,(evidence/(tag+'.err')).read_text(encoding='utf8',errors='replace')[-640:],flush=True)
            raise RuntimeError('incomplete series')
        safety=read(path/'safety.json')
        must(safety['no_clients']and safety['save_unchanged']and safety['original_binaries_unchanged']and not safety['faults'],'safety boundary')
        print('PASS',tag,round(record['elapsed'],2),(evidence/(tag+'.out')).read_text(encoding='utf8',errors='replace').strip().splitlines()[-1],flush=True)
    print('PASS COMPLETE',key,len(jobs),stamp(),flush=True)
if __name__=='__main__':execute(sys.argv[1])
