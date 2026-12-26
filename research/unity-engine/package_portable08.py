"""Ship the established seven examples plus standard-library native timing examples."""
from pathlib import Path
import sys,os,zipfile,subprocess,tempfile,hashlib,json
import package_portable as older
ADDITIONS=['NATIVE_EXAMPLES.md','pure_result.py','native_capacity_export.py','arrival_contract.py','time_bands.py',
   'test_portable_work.py','test_pure_result.py','test_arrival_contract.py','matched-results/no-planner26.json',
   'matched-results/native-width-eight26.json','matched-results/native-width-top26.json','matched-results/image-intervals26.json']
def build(path):
    before=list(older.FILES)
    try:
        older.FILES.extend(ADDITIONS)
        older.package(path)
    finally:older.FILES[:]=before
    with tempfile.TemporaryDirectory()as tmp:
        root=Path(tmp).resolve()
        with zipfile.ZipFile(path)as z:
            if z.namelist()!=before+ADDITIONS+['sources.json']:raise ValueError('unexpected contents')
            hashes=json.loads(z.read('sources.json'))
            for name,digest in hashes.items():
                target=(root/name).resolve()
                raw=z.read(name)
                if not target.is_relative_to(root)or hashlib.sha256(raw).hexdigest()!=digest:raise ValueError(name)
                target.parent.mkdir(exist_ok=True,parents=True)
                with target.open('xb')as fh:fh.write(raw)
        env={k:v for k,v in os.environ.items()if not k.startswith(('PYTHONPATH','SKUL_','PILOT_','LAB_'))}
        for args in [['-m','unittest','discover','-q'],['pure_result.py',ADDITIONS[-4]],
                     ['native_capacity_export.py',ADDITIONS[-3]],['native_capacity_export.py',ADDITIONS[-2]],['time_bands.py',ADDITIONS[-1]]]:
            proc=subprocess.run([sys.executable,'-B','-S',*args],cwd=root,capture_output=True,timeout=90,env=env,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt'else 0)
            if proc.returncode:raise RuntimeError((proc.stdout+proc.stderr)[-840:])
            print('VERIFIED',args[-1],(proc.stdout+proc.stderr).decode('utf8','replace').strip()[-120:])
    print('COMPLETE',len(hashes),path.stat().st_size,hashlib.sha256(path.read_bytes()).hexdigest())
if __name__=='__main__':build(Path(sys.argv[1]))
