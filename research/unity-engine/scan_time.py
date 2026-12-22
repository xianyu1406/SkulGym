"""Read only managed metadata in the lab copy. Distinguish constructor variants.
The CSV stores references and domain decisions, no disassembled game bodies.
"""
from engine_run import *
from collections import Counter
import csv

def pick(asm,source,func,target):
    return asm[:-4],source.replace('/','+'),func,target.split('.')[-1]

def catalog(label):
    lab=envroot('SKUL_LAB');e=envroot('SKUL_EVIDENCE')
    temp=lab/'temp'/slug(label);temp.mkdir()
    out=e/'核验'/slug(label);out.mkdir()
    managed=lab/'content/Skul_Data/Managed'
    refs=[p for p in sorted(managed.glob('*.dll')) if not p.name.startswith(('Unity','System','Mono','Microsoft','mscor','netstand'))]
    refs.append(lab/'stage9b/bin/SkulGym.dll')
    # Review only application-level references. No platform implementation is executed.
    lib=lab/'content/BepInEx/core/Mono.Cecil.dll';copy=temp/lib.name
    shutil.copyfile(lib,copy)
    src=here/'ClockInventory.cs';code=src.read_text(encoding='utf8')
    anchor='other.DeclaringType.FullName+"."+other.Name);'
    must(code.count(anchor)==1,'inventory schema')
    ins=r'other.DeclaringType.FullName+"."+other.Name+"\t"+other.Parameters.Count+"\t"+i.Offset);'
    code=code.replace(anchor,ins)
    local=temp/src.name;local.write_text(code,encoding='utf8')
    tool=temp/'ClockInventory.exe'
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    run=subprocess.run([str(compiler),'/nologo','/target:exe','/out:'+str(tool),'/r:'+str(copy),str(local)],
        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,cwd=temp,timeout=30,creationflags=subprocess.CREATE_NO_WINDOW)
    (out/'compile.log').write_bytes(run.stdout);run.check_returncode()
    run=subprocess.run([str(tool),*map(str,refs)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,cwd=temp,
                       timeout=60,creationflags=subprocess.CREATE_NO_WINDOW)
    (out/'inventory.err').write_bytes(run.stderr);run.check_returncode()
    sites={tuple(row[:4]):row[4] for row in read(here/'simulation_sites.json')}
    seen=Counter();routes=Counter();types=Counter();constructors=Counter();rows=[]
    for line in run.stdout.decode('utf-8-sig').splitlines():
        asm,group,source,func,target,arity,offset=line.split('\t')
        route='engine'
        ref=pick(asm,source,func,target)
        if ref in sites:
            route='simulation_offline_candidate'
            seen[ref]+=1
        elif group=='random':
            route='rng_unmodified'
            if target=='System.Random..ctor':
                constructors[('argument' if int(arity)else 'default')]+=1
        elif asm=='SkulGym.dll' and group=='wall':
            route='agent_candidate' if target.endswith('.get_realtimeSinceStartup') else 'watchdog_and_measurement'
        elif group in ('unscaled','wall','realtime_or_mode','audio'):route='audit_unvirtualized'
        routes[route]+=1;types[group]+=1
        rows.append([asm,source,func,offset,group,target,arity,route])
    must(dict(seen)==sites,'clock candidate inventory changed')
    with (out/'catalog.csv').open('x',encoding='utf-8-sig',newline='')as f:
        w=csv.writer(f);w.writerow(['component','type','caller','offset','domain','api','arguments','treatment']);w.writerows(rows)
    report=dict(utc=stamp(),count=len(rows),groups=types,routes=routes,random_constructor=constructors,source=sha(src),generator=sha(Path(__file__)),
          support=sha(lib),inventory=sha(out/'catalog.csv'),selector=sha(here/'simulation_sites.json'),assemblies={p.name:sha(p) for p in refs})
    save(out/'coverage.json',report)
    print(len(rows),types,routes,constructors)
if __name__=='__main__':catalog(sys.argv[1])
