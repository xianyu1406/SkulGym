"""Assemble only project-authored source. No binaries, engine, profile or machine settings."""
import argparse,hashlib,json,shutil,tempfile
from pathlib import Path
from engine_run import sha,read,must
def recover(destination):
    base=Path(__file__).resolve().parent
    src=base.parent/'local-return';config=read(base/'source_map.json')
    must(destination.resolve()==destination and not destination.exists(),'new unoccupied destination only')
    records=[]
    for k,q in config['files'].items():
        name=src/q['path'];out=destination/k
        must(name.resolve()==name and name.is_relative_to(src)and name.is_file()and sha(name)==q['sha'],'source version '+k)
        must(out.resolve()==out and out.is_relative_to(destination),'output layout')
        records.append((name,out,q['sha']))
    must(len(records)==159,'unexpected source count')
    destination.mkdir(parents=True,exist_ok=False)
    for p,d,h in records:
        d.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(p,d);must(sha(d)==h,'restoration')
    print('PASS exact original source and model files',len(records))
    print('Frozen compiled plugin fingerprint',config['binary_sha'])
    print('A new local compile has its own identity. Validate before comparing environments.')
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('destination',type=Path)
    recover(p.parse_args().destination.absolute())
