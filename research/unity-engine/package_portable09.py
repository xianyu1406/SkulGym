"""Rebuild a minimal archive. No games, dlls, saves, trained weights or launch control."""
from pathlib import Path
import sys,os,zipfile,subprocess,tempfile,hashlib,json
import package_portable as old
from package_portable08 import ADDITIONS
FILES=['BOUNDARIES.md','capacity_choice.py','test_capacity_choice.py','paired_completion.py','test_paired_completion.py',
       'frame_page.py','frame_page_plus.py','test_frame_page.py','test_frame_page_plus.py',
       'variable_clock.py','test_variable_clock.py','clock_transfer.py','test_clock_transfer.py',
       'tape_packet.py','test_tape_packet.py','wire_account.py','test_wire_account.py','title_costs.py','test_title_costs.py']
DATA=['native-width-upper26','native-width-stagger26','native-width-title2_26','native-width-title3_26','native-width-express26',
    'censored-work26','realtime-reply26','variable-residual26']
ARCHIVE=ADDITIONS+FILES+['matched-results/'+f+'.json'for f in DATA]

def make(path):
    baseline=old.FILES.copy()
    try:
        old.FILES.extend(ARCHIVE)
        if len(set(old.FILES))!=len(old.FILES):raise ValueError('duplicate')
        old.package(path)
    finally:old.FILES[:]=baseline
    with tempfile.TemporaryDirectory()as temp:
        root=Path(temp).resolve()
        with zipfile.ZipFile(path)as z:
            if z.namelist()!=baseline+ARCHIVE+['sources.json']:raise ValueError('contents')
            files=json.loads(z.read('sources.json'))
            for n,s in files.items():
                dest=(root/n).resolve();v=z.read(n)
                if not dest.is_relative_to(root)or old.digest(v)!=s:raise ValueError('member or digest')
                dest.parent.mkdir(parents=True,exist_ok=True)
                with dest.open('xb')as f:f.write(v)
        env={k:v for k,v in os.environ.items()if not k.startswith(('SKUL_','LAB_','PILOT_','PYTHONPATH','PYTHONHOME'))}
        env['PYTHONUTF8']='1'
        checks=[['-m','unittest','discover','-q'],['pure_result.py','matched-results/no-planner26.json'],
           ['time_bands.py','matched-results/image-intervals26.json'],['paired_completion.py','matched-results/censored-work26.json'],
           ['wire_account.py','matched-results/realtime-reply26.json'],['clock_transfer.py','matched-results/variable-residual26.json'],
           ['frame_page_plus.py','report.html']]
        checks+=[['native_capacity_export.py',p.relative_to(root).as_posix()]for p in sorted((root/'matched-results').glob('native-width*.json'))]
        for args in checks:
            result=subprocess.run([sys.executable,'-B','-S',*args],cwd=root,env=env,capture_output=True,timeout=90,
                         creationflags=(subprocess.CREATE_NO_WINDOW if os.name=='nt'else 0))
            if result.returncode:raise RuntimeError(str(args)+' '+(result.stdout+result.stderr)[-1300:].decode('utf8','replace'))
            print('PASSED',*args,flush=True)
            if args[0]=='-m':print(result.stderr.decode('utf8','replace')[-128:].strip())
        html=old.digest((root/'report.html').read_bytes());print('RENDERED',html)
    print('PORTABLE',len(files),path.stat().st_size,old.digest(path.read_bytes()),flush=True)
if __name__=='__main__':make(Path(sys.argv[1]))
