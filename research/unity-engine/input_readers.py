"""Count direct consumers of the two observed timing flags in privately held managed metadata.
This is not a dynamic call trace. Only tagged references and aggregate counts are retained.
"""
from engine_run import *
from collections import Counter,defaultdict

def inspect(name,build):
    d=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    folder=d/'temp'/slug(name);folder.mkdir()
    m=d/'content/Skul_Data/Managed';frozen=read(e/'基准/installation.json')
    inputs={m/p:row['sha']for k,row in frozen['files'].items()
           if k.startswith('Skul_Data/Managed/')and k.endswith('.dll')for p in [k.split('/')[-1]]}
    must(set(m.glob('*.dll'))==set(inputs)and all(sha(p)==digest for p,digest in inputs.items()),'managed manifest')
    candidate=d/'builds'/slug(build)/'bin/SkulGym.dll';old=d/'stage9b/bin/SkulGym.dll'
    must(sha(candidate)==read(e/'核验/rebuild14.json')['comparison']['second']and
         sha(old)==read(e/'基准/controller.json')['files']['bin/SkulGym.dll'],'controllers')
    lib=folder/'Mono.Cecil.dll';shutil.copyfile(d/'content/BepInEx/core/Mono.Cecil.dll',lib)
    must(sha(lib)==read(e/'核验/waitsites25.json')['support'],'same reader library')
    scanner=here/'InputReferences.cs';exe=folder/'InputReferences.exe'
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    subprocess.run([str(compiler),'/nologo','/target:exe','/out:'+str(exe),'/r:'+str(lib),str(scanner)],cwd=folder,check=True,creationflags=subprocess.CREATE_NO_WINDOW)
    evidence={}
    for role,paths in [('managed',sorted(inputs)),('original',[old]),('candidate',[candidate])]:
        raw=subprocess.check_output([str(exe),*map(str,paths)],cwd=folder,creationflags=subprocess.CREATE_NO_WINDOW)
        data=[];visited={}
        for z in raw.decode('utf-8-sig').splitlines():
            row=z.split('\t')
            if row[1]=='#':
                must(len(row)==3 and row[0]not in visited,'inventory count')
                visited[row[0]]=int(row[2]);continue
            must(len(row)==8,'schema')
            data.append(dict(zip(['file','kind','owner','method','operation','target','member','offset'],row,strict=True)))
        digests={f.name:sha(f)for f in paths}
        must(set(visited)==set(digests),'coverage')
        totals=Counter();other=Counter();calls=Counter()
        for x in data:
            if x['target'].startswith('InControl.'):
                totals[x['kind']]+=1
                if x['file']!='InControl.dll':other[x['kind']]+=1
                if x['member']=='get_WasRepeated':calls[x['file']]+=1
        evidence[role]=dict(hashes=digests,methods=visited,total=totals,outside_library=other,direct_repeat_getter=calls,sites=data)
        print(role,len(visited),sum(visited.values()),totals,'outside',other,calls)
    save(e/'核验'/(slug(name)+'.json'),dict(views=evidence,metadata_reader=sha(lib),tool=sha(scanner),program=sha(Path(__file__)),
        boundary='Explicit managed metadata references only. The candidate and baseline are inspected separately. Inheritance, translation, reflection, native consumers, dynamic code, internal propagation and actual execution require independent checks.'))
if __name__=='__main__':inspect(*sys.argv[1:3])
