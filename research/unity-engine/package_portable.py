"""Produce and independently verify the dependency-free evidence contract."""
from __future__ import annotations
from pathlib import Path
import hashlib,zipfile,tempfile,sys,subprocess,os,json
HERE=Path(__file__).resolve().parent
FILES=['tick_contract.py','phase_gate.py','trace_exchange.py','phase_pack.py','test_tick.py',
       'test_phase.py','test_exchange.py','PORTABLE.md','data/clock-intervals.json','data/clock-other-scenes.json',
       'session_contract.py','clock_accounting.py','test_session.py','test_periods.py','epoch_digest.py','data/reset-intervals.json',
       'sampling_contract.py','test_sampling_contract.py','data/sampling-example.json',
       'action_contract.py','press_contract.py','test_action_contract.py','test_press_contract.py',
       'work_example.py','candidate_example.py','window_example.py','data/work-sample.json','data/candidate-work.json','data/action-windows.json',
       'test_work_example.py','test_candidate_example.py','test_window_example.py',
       'cohort_contract.py','cohort_example.py','test_cohort_contract.py','data/parallel-work.json',
       'repeat_contract.py','repeat_example.py','test_repeat_contract.py','data/hold-intervals.json','test_hold_examples.py',
       'queue_example.py','data/queue-intervals.json','test_queue_example.py']
def digest(data):return hashlib.sha256(data).hexdigest()
def package(path):
    if path.exists()or path.suffix!='.zip'or path.absolute()!=path.resolve():raise ValueError('new package path only')
    sums={name:digest((HERE/name).read_bytes())for name in FILES}
    with zipfile.ZipFile(path,'x',zipfile.ZIP_DEFLATED,compresslevel=6)as z:
        for name in FILES:
            part=zipfile.ZipInfo(name,(2026,1,1,0,0,0));part.compress_type=zipfile.ZIP_DEFLATED
            z.writestr(part,(HERE/name).read_bytes())
        z.writestr(zipfile.ZipInfo('sources.json',(2026,1,1,0,0,0)),json.dumps(sums,sort_keys=True,indent=1)+'\n')
    with tempfile.TemporaryDirectory()as t:
        root=Path(t).resolve()
        with zipfile.ZipFile(path,'r')as z:
            if z.namelist()!=[*FILES,'sources.json']:raise ValueError('members')
            for member in z.namelist():
                p=root/member
                if not p.resolve().is_relative_to(root):raise ValueError('member')
                p.parent.mkdir(parents=True,exist_ok=True)
                content=z.read(member)
                if member in sums and sums[member]!=digest(content):raise ValueError(member)
                with p.open('xb')as f:f.write(content)
        env={k:v for k,v in os.environ.items()if not k.startswith(('PYTHONPATH','SKUL_','LAB_','PILOT_'))}
        for parts in [('-m','unittest','-q','test_tick','test_phase','test_exchange','test_session','test_periods','test_sampling_contract','test_press_contract','test_action_contract','test_work_example','test_candidate_example','test_window_example',
                       'test_repeat_contract','test_cohort_contract','test_hold_examples','test_queue_example'),('queue_example.py',),('repeat_example.py',),('cohort_example.py',),('phase_pack.py',),('epoch_digest.py',),('sampling_contract.py',),
                      ('trace_exchange.py','phase','--period','0.02','--reference','0.002','--candidate','0.011','0.014','0.029','0.018')]:
            subprocess.run([sys.executable,'-B','-S',*parts],check=True,cwd=root,timeout=60,env=env,creationflags=(subprocess.CREATE_NO_WINDOW if os.name=='nt'else 0))
    print('PASS standalone package',len(FILES),path.stat().st_size,digest(path.read_bytes()))
if __name__=='__main__':package(Path(sys.argv[1]))
