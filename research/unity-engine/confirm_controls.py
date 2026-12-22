"""Pre-declared independent engineering panel. Build jobs from attested original input tapes."""
from __future__ import annotations
from fidelity import *
from engine_run import envroot,stamp
import os,time
def validate_sources(base):
    cfg=base/'基准';work=base/'work';runs=base/'实验'
    rule=read(cfg/'limits01.json')
    must(sha(cfg/'limits01.json')=='b8b0d99eb2e5daee11531c414f7f678c4721858d80eb04f22f03c270c25a723c','plan')
    inputs=read(work/'fixed_sources02.json')
    plans=read(cfg/'design02.json');fix=read(cfg/'revision02.json')
    must(sha(cfg/'design02.json')==fix['updated']and rule['source']==fix['original'],'amended conditions')
    must([job[2]for job in inputs['jobs']]==rule['order'],'unseen list order')
    rows=[]
    for job in inputs['jobs']:
        case=job[2];name=job[0];d=runs/name
        original=read(d/'manifest.json');candidate=plans['cases'][case]
        must(original['options']['build']=='stock'and original['case']==candidate,'fixed condition')
        result=read(d/'safety.json')
        must(result['save_unchanged']and result['no_clients']and result['original_binaries_unchanged']and not result['faults'],'launcher')
        t=d/'slot01';s=read(t/'e000/result.json');n=s['frames'];a=t/'actions.bin'
        must(0<n<=7200 and a.stat().st_size==n*4,'actual tape length')
        with gzip.open(t/'ledger.bin.gz','rb')as g:
            fields=read(t/'planmeta.json')['columns'].split()
            v=np.frombuffer(g.read(),'<f4').reshape(-1,len(fields));keys=np.fromfile(a,'<i4')
        field=lambda k:v[:,fields.index(k)]
        must(len(v)==n and np.array_equal(field('frame'),np.arange(n)) and np.array_equal(field('sent'),keys),'source clocks')
        must((field('sampled')[1:]==262143).all()and np.array_equal(field('held')[1:],keys[:-1]),'source command readback')
        last=read(t/'e000/latest.json')
        must(last['frame']==n and last['sampled']==262143 and last['held']==int(keys[-1]),'final edge')
        rows.append(dict(case=case,source=name,frames=n,tape=sha(a),terminal=s['terminal'],ledger=sha(t/'ledger.bin.gz'),
                      conditions=sha(d/'manifest.json'),profile=sha(t/'start.json'),hashes=sha(d/'safety.json')))
    must(len(rows)==len({q['case']for q in rows})==24,'source coverage')
    return rows
def job_plan(base,slot='confirm01',build='meter01'):
    rows=validate_sources(base)
    root=base/'核验'/slot
    root.mkdir(exist_ok=False)
    jobs=[]
    for i,r in enumerate(rows):
        source='@runs/'+r['source']+'/slot01/actions.bin'
        order=['a1','b1','b2','a2']if i%2==0 else ['b1','a1','a2','b2']
        for variant in order:
            key=slot+'_'+str(i+1).zfill(2)+variant
            jobs.append([key,'--mode','full','--build',build,'--case',r['case'],'--frames',str(r['frames']),'--batch','960',
                '--threads',('0'if variant.startswith('a')else'1'),'--tape',source,'--extra','{"LAB_RANDOM":"1","LAB_DETAIL":"0"}'])
    save(root/'source_tapes.json',dict(created=stamp(),seeds=len(rows),entries=rows))
    save(base/'work'/(slot+'.json'),dict(purpose='24 fresh starts x four controlled launches. ABBA/BAAB, same tape per start, active FPS, controlled prefix and drift. Not a training or formal evaluation job.',
        issued=stamp(),jobs=jobs,driver=sha(Path(__file__).with_name('engine_run.py')),guard=sha(Path(__file__).with_name('resources.py')),
        inputs=sha(root/'source_tapes.json'),source_check=sha(Path(__file__)),until=1798044000))
    print('PASS controlled starts',len(rows),len(jobs),sum(r['frames']for r in rows),'source frames')
if __name__=='__main__':job_plan(envroot('SKUL_EVIDENCE'),sys.argv[1])
