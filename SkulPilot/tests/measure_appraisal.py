"""Isolated, offline comparison. Does not start the game or read a save."""
import argparse,gzip,hashlib,json,os,platform,shutil,statistics,subprocess,sys,time
from pathlib import Path

def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def ensure(ok,condition):
    if not ok:raise ValueError(condition)
def read(path):return json.loads(path.read_bytes())
def git(root,*args):
    return subprocess.check_output(['git','-C',str(root),*args],creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)).decode().strip()
def run(output,tag,cmd,cwd):
    t=time.monotonic()
    log=output/(tag+'.out');err=output/(tag+'.err')
    with log.open('xb')as f,err.open('xb')as g:
        cp=subprocess.run(cmd,stdout=f,stderr=g,cwd=cwd,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),
              timeout=840,env={k:v for k,v in os.environ.items() if not k.startswith('PILOT_')})
    elapsed=time.monotonic()-t
    meta=dict(action=tag,elapsed=elapsed,status=cp.returncode,stdout=digest(log),stderr=digest(err))
    with (output/'timeline.jsonl').open('a')as g:g.write(json.dumps(meta)+'\n')
    print(tag,round(elapsed,3),cp.returncode,flush=True)
    ensure(cp.returncode==0,tag+" failed, see retained output")
    return log

def evaluate(output,first,current):
    ensure(os.name=='nt','Windows compiler required for the archived offline harness')
    compiler=Path(os.environ['WINDIR'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
    output.mkdir(exist_ok=False)
    fields=['src/'+k+'.cs'for k in ['Valuation','Loadout','Shelf','Evolution','Pool','Consequences']]
    fields+=['learning/PoolCheck.cs','learning/PermitCheck.cs']
    models=['models/pool.json','models/loadout.json']
    vectors=['learning/fixtures/'+x for x in ['checks.json','offers.tsv.gz','inscriptions.tsv.gz']]
    ids={}
    for name,path in [('source',first),('candidate',current)]:
        ensure(not git(path,'status','--porcelain','--','.'),'uncommitted '+name)
        ids[name]=dict(commit=git(path,'rev-parse','HEAD'),files={k:digest(path/k) for k in fields+vectors+models})
    changes=[k for k in fields+models+vectors if ids['source']['files'][k]!=ids['candidate']['files'][k]]
    ensure(changes==['src/Valuation.cs','src/Pool.cs'],'narrow comparison')
    checks=read(current/vectors[0])
    for k in ['offers.tsv','inscriptions.tsv']:
        (output/k).write_bytes(gzip.decompress((current/'learning/fixtures'/(k+'.gz')).read_bytes()))
        ensure(digest(output/k)==checks[k]['digest'],k)
    offers=(output/'offers.tsv').read_text(encoding='utf8').splitlines()
    count=len({row.split('\t')[1]for row in offers})
    comparison=current/'tests/CompareAppraisal.cs'
    spec=dict(**ids,compiler=digest(compiler),driver=digest(Path(__file__)),benchmark=digest(comparison),
              changes=changes,prices=len(offers),unique=count,runtime=platform.system())
    with (output/'spec.json').open('x')as f:json.dump(spec,f,indent=1,sort_keys=True)
    def build(tag,root,paired):
        exe=output/(tag+'.exe')
        cmd=[str(compiler),'/nologo','/warn:0','/optimize+','/codepage:65001','/utf8output',
             '/reference:System.Web.Extensions.dll','/out:'+str(exe)]
        cmd+=['/define:MEASURE_APPRAISAL','/main:SkulGym.CompareAppraisal',str(comparison)] if paired else ['/main:SkulGym.GateChecks']
        run(output,'build_'+tag,cmd+[str(root/x)for x in fields],output)
        return exe
    base=build('baseline',first,False);test=build('candidate',current,False);bench=build('paired',current,True)
    def execute(tag,exe):
        return run(output,tag,[str(exe),*[str(current/k)for k in models],str(output/'inscriptions.tsv'),str(output/'offers.tsv')],output)
    left=execute('reference',base);right=execute('candidate',test)
    ensure(left.read_bytes()==right.read_bytes(),'output mismatch')
    attempts=[json.loads(row)for row in right.read_text(encoding='utf-8-sig').splitlines()]
    ensure(len(attempts)==len(offers),'all price cases')
    data=execute('paired',bench)
    rows=[s.split('\t')for s in data.read_text(encoding='utf-8-sig').splitlines()]
    ensure(len(rows)==count*4,'complete blocks')
    results=[]
    for i in range(count):
        sample=rows[i*4:(i+1)*4]
        ensure(all(len(row)==8 and int(row[0])==i and int(row[1])==n for n,row in enumerate(sample)),'sequence')
        order=['reference','shared','shared','reference']if i%2==0 else ['shared','reference','reference','shared']
        ensure([z[2]for z in sample]==order and len({z[7]for z in sample})==len({z[6]for z in sample})==1,'order and all bits')
        mean={k:statistics.mean(int(z[3])/int(z[4])for z in sample if z[2]==k) for k in ('reference','shared')}
        results.append(dict(**mean,row=i,checked=int(sample[0][6]),rate=mean['reference']/mean['shared'],
                 collections={k:sum(int(z[5])for z in sample if z[2]==k)for k in mean}))
    ratio=statistics.geometric_mean(x['rate']for x in results)
    summary=dict(identical=True,prices=len(offers),cases=len(results),archive=digest(output/'spec.json'),answers=digest(right),
        assigned=len(rows),verified_pairs=sum(x['checked']for x in results),reference=statistics.mean(x['reference']for x in results),
        shared=statistics.mean(x['shared']for x in results),rate_geometric=ratio,improved=sum(x['rate']>1 for x in results),
        scale_min=min(x['rate']for x in results),scale_max=max(x['rate']for x in results),
        eligible=ratio>1.1 and sum(x['checked']for x in results)>0,
        allowed=sum(bool(x['allowed'])for x in attempts),table=results,
        scope='Only the offline historical estimator; not whole-player throughput or a claim about native engine behavior.')
    with (output/'summary.json').open('x')as f:json.dump(summary,f,allow_nan=False,sort_keys=True,indent=1)
    print({k:v for k,v in summary.items()if k not in ('table','scope')},flush=True)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('original',type=Path);p.add_argument('output',type=Path)
    a=p.parse_args();evaluate(a.output.resolve(),a.original.resolve(),Path(__file__).resolve().parents[1])
