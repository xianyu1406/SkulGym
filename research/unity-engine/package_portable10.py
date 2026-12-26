"""Reproducible extension of the offline standard-library diagnostic kit."""
import os,sys,json,subprocess,tempfile,zipfile
from pathlib import Path
import package_portable09 as previous
from package_portable import digest

ADD=['REPRODUCE_10.md','balanced_runs.py','test_balanced_runs.py','era_contrast.py','test_era_contrast.py',
     'scene_costs.py','test_scene_costs.py','residual_followup.py','test_residual_followup.py',
     'scene_trace.py','test_scene_trace.py','reset_account.py','test_reset_account.py','load_intervals.py',
     'test_load_intervals.py','workload_report.py','workload_page.in','test_workload_report.py']
DATA=['balanced-engine_gc26','balanced-engine_l3_26','phase-outcome26','scene-costs26','hero-capacity26','hero-replication26','engine-era-26']
def build(out):
    prior=previous.ARCHIVE
    try:
        previous.ARCHIVE=prior+ADD+['matched-results/'+name+'.json'for name in DATA]
        previous.make(out)
    finally:previous.ARCHIVE=prior
    with tempfile.TemporaryDirectory()as work:
        root=Path(work).resolve()
        with zipfile.ZipFile(out)as z:
            items=json.loads(z.read('sources.json'))
            if (len(items)+1!=len(z.namelist()) or set(items)|{'sources.json'}!=set(z.namelist())
                or z.testzip() is not None):raise ValueError('inventory')
            for key,h in items.items():
                target=(root/key).resolve();b=z.read(key)
                if not target.is_relative_to(root)or digest(b)!=h:raise ValueError('member')
                target.parent.mkdir(parents=True,exist_ok=True)
                with target.open('xb')as f:f.write(b)
        env={k:v for k,v in os.environ.items()if not k.startswith(('PYTHONHOME','PYTHONPATH','LAB_','PILOT_','SKUL_'))}
        env.update(PYTHONUTF8='1',PYTHONDONTWRITEBYTECODE='1')
        tasks=[['workload_report.py','results.html']]
        for name,module in zip(DATA,['balanced_runs','balanced_runs','residual_followup','scene_costs',
                  'native_capacity_export','native_capacity_export','era_contrast']):
            tasks.append([module+'.py','matched-results/'+name+'.json'])
        for task in tasks:
            v=subprocess.run([sys.executable,'-S','-B',*task],cwd=root,capture_output=True,env=env,timeout=60,
                 creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt'else 0)
            if v.returncode:raise ValueError((v.stdout+v.stderr).decode('utf8','replace')[-1200:])
            print('CHECKED',*task)
        h=digest((root/'results.html').read_bytes())
        if h!=json.loads((root/'results.sources.json').read_bytes())['report']:raise ValueError('report digest')
        print('PAYLOAD',len(items),'MEMBERS',len(items)+1,'REPORT',h,'PACKAGE',digest(out.read_bytes()))
if __name__=='__main__':build(Path(sys.argv[1]))
