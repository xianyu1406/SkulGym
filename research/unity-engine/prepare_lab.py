"""Create new, private, version-checked installations without starting the game.
The original commercial game assets must already be available locally. Nothing
is downloaded, no persistent service is installed, and user saves are not imported.
"""
from __future__ import annotations
import argparse,datetime,os,json,hashlib,shutil,subprocess,zipfile,sys
from pathlib import Path
from engine_run import here,save,read,sha,must
from reproduce_source import recover
def filecopy(src,dst,expected):
    must(src.resolve()==src and dst.resolve()==dst and not dst.exists(),'conflicting or linked path')
    must(src.is_file()and sha(src)==expected,'unrecognized source '+src.name)
    dst.parent.mkdir(exist_ok=True,parents=True)
    with dst.open('xb')as out,src.open('rb')as f:shutil.copyfileobj(f,out,1024**2)
    must(sha(dst)==expected and not src.samefile(dst),'unverified new file')
def make_lane(d,e,n):
    must(d.resolve()==d and e.resolve()==e and 1<=n<=8,'lane')
    index=e/'基准/installation.json';m=read(index)
    game=d/'instances'/str(n)/'Skul'
    must(not game.exists()and game.resolve()==game,'reserved instance already exists')
    src=d/'content';items={}
    for k,prop in m['files'].items():
        p=src/k;q=game/k
        must(p.resolve()==p and p.is_relative_to(src) and q.resolve()==q and q.is_relative_to(game),'path escapes current sandbox')
        q.parent.mkdir(parents=True,exist_ok=True)
        shared=k.startswith(('MonoBleedingEdge/','Skul_Data/','2020.3.34/','BepInEx/core/'))or k=='UnityPlayer.dll'
        if shared:
            must(sha(p)==prop['sha'],'content changed')
            q.hardlink_to(p)
            must(p.samefile(q),'resource not shared')
        else:filecopy(p,q,prop['sha'])
        items[k]=[q.stat().st_mtime_ns,shared]
    c='BepInEx/config/BepInEx.cfg'
    filecopy(src/c,game/c,m['private_config'])
    (game/'BepInEx/plugins').mkdir(exist_ok=True)
    save(game.parent/'prepared.json',dict(inst=sha(index),files=items))
def init(d,e,installed,binary=None):
    must(os.name=='nt','the isolated runner currently requires Windows')
    roots=[d,e,installed,here]
    must(all(r.resolve()==r and r!=Path(r.anchor)for r in roots),'real paths required')
    must(all(a!=b and not a.is_relative_to(b)and not b.is_relative_to(a)for a in (d,e)for b in (installed,here)),'choose workspaces outside the installation and checkout')
    must(not d.is_relative_to(e)and not e.is_relative_to(d),'use separate workspace and evidence directories')
    must(not d.exists() and not e.exists(),'both target directories must be new')
    facts=read(here/'expected_game.json');base=read(here/'source_map.json')
    for k,h in facts['files'].items():
        p=installed/k
        must(p.resolve()==p and p.is_relative_to(installed)and sha(p)==h,'game file not validated: '+k)
    config='BepInEx/config/BepInEx.cfg'
    source=(installed/config).read_text(encoding='utf-8-sig').replace('Enabled = true','Enabled = false')
    must(hashlib.sha256(source.encode()).hexdigest()==facts['config_text_sha256'],'configuration mismatch')
    for path in (d,e):
        must(shutil.disk_usage(path.anchor).free>12*2**30,'insufficient staging space')
    d.mkdir(parents=True);e.mkdir(parents=True)
    for k in ('基准','实验','核验','work'): (e/k).mkdir()
    (d/'temp').mkdir()
    assets={}
    for k,h in facts['files'].items():
        dest=d/'content'/k;filecopy(installed/k,dest,h);v=dest.stat()
        assets[k]=dict(n=v.st_size,sha=h,mtime=v.st_mtime_ns)
    c=d/'content'/config;c.parent.mkdir(exist_ok=True)
    c.write_text(source,encoding='utf8',newline='\n')
    index=e/'基准/installation.json'
    save(index,dict(version=facts['version'],files=assets,private_config=sha(c),count=len(assets)))
    ref=d/'stage9b';recover(ref)
    if binary is not None:
        filecopy(binary,ref/'bin/SkulGym.dll',base['binary_sha'])
    else:
        subprocess.run(['pwsh.exe','-NoProfile','-NonInteractive','-File',str(ref/'Build.ps1'),'-Game',str(d/'content')],
                    creationflags=subprocess.CREATE_NO_WINDOW,check=True,env={**os.environ,'TEMP':str(d/'temp'),'TMP':str(d/'temp')})
    frozen={k:sha(ref/k) for k in base['files']}
    frozen['bin/SkulGym.dll']=sha(ref/'bin/SkulGym.dll')
    identity=hashlib.sha256(json.dumps({str(Path(k)):v for k,v in frozen.items()},sort_keys=True).encode()).hexdigest()
    save(e/'基准/controller.json',dict(identity=identity,files=frozen,compiled_same=frozen['bin/SkulGym.dll']==base['binary_sha'],native_source_commit=base['git']))
    q=read(here/'engineering_cases.json')
    save(e/'基准/design02.json',dict(**q,program=identity,installation=sha(index)))
    make_lane(d,e,1)
    print('PASS isolated copies, assets',len(assets),'reference',identity,'exact binary',base['binary_sha']==frozen['bin/SkulGym.dll'])
def main():
    a=argparse.ArgumentParser();a.add_argument('command',choices=['new','add-lane']);a.add_argument('--work',type=Path,required=True);a.add_argument('--evidence',type=Path,required=True)
    a.add_argument('--installation',type=Path);a.add_argument('--binary',type=Path);a.add_argument('--slot',type=int)
    q=a.parse_args()
    if q.command=='new':
        must(q.installation is not None,'installed game required')
        init(q.work.absolute(),q.evidence.absolute(),q.installation.absolute(),q.binary.absolute()if q.binary else None)
    else:make_lane(q.work.absolute(),q.evidence.absolute(),q.slot)
if __name__=='__main__':main()
