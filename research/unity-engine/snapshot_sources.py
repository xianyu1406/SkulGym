"""Seal the working harness and versioned overlay assemblies to local evidence only."""
import zipfile
from engine_run import *
def seal(tag):
    dest=envroot('SKUL_EVIDENCE')/'基准'/slug(tag);dest.mkdir()
    builds=envroot('SKUL_LAB')/'builds'
    units={}
    for p in here.rglob('*'):
        if p.is_file() and p.suffix in ('.py','.cs','.cu','.json','.in','.md','.css') and '__pycache__' not in p.parts:
            must(p.resolve()==p and p.stat().st_size<2**24,'unexpected source')
            units['tools/'+p.relative_to(here).as_posix()]=p
    ids={}
    for b in sorted(builds.iterdir()):
        if not (b/'manifest.json').is_file():continue
        m=read(b/'manifest.json')
        binary=b/'bin/SkulGym.dll'
        must(m['dll']==sha(binary),'overlay altered')
        ids[b.name]=m['dll']
        extra=[b/k for k in ('calls.json','journal.json','planner.json','reuse.json','witness.json','scope.json','split.json','geometry.json','view.json','Build.ps1')if (b/k).is_file()]
        for p in [binary,b/'manifest.json',*extra,*sorted((b/'src').glob('*.cs'))]:
            must(p.resolve()==p and p.stat().st_size<2**24,'unexpected private build file')
            k='overlay/'+p.relative_to(builds).as_posix()
            units[k]=p
    audit=dest/'local-only.zip'
    values={k:sha(p)for k,p in units.items()}
    with zipfile.ZipFile(audit,'x',compression=zipfile.ZIP_DEFLATED,compresslevel=2)as f:
        for k,p in sorted(units.items()):f.write(p,k)
    with zipfile.ZipFile(audit)as f:
        must(len(f.namelist())==len(values),'count')
        for k,v in values.items():must(hashlib.sha256(f.read(k)).hexdigest()==v,'round trip')
    save(dest/'manifest.json',dict(archive=sha(audit),at=stamp(),files=values,overlays=ids,git_base=subprocess.check_output(['git','rev-parse','HEAD'],cwd=here).decode().strip()))
    print('PASS verified local harness',tag,len(units),'entries',len(ids),'overlays',audit.stat().st_size)
if __name__=='__main__':seal(sys.argv[1])
