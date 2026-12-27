"""Resume only a denied preflight, without replacing an actual attempt."""
import sys,time,os,json,subprocess,hashlib
from pathlib import Path
E=Path(os.environ['SKUL_EVIDENCE']);root=E/'work/peak_phases27'
sys.path.insert(0,str(root))
from engine_run import sha,save,read,must,stamp,slug
from actor_study import idle,screen
from actor_review import audit
from actor_query_trial import detail
from player_overlay import checked_plan,review

def resume(tag):
    e,p,s=checked_plan(tag);book=e/'work'/(tag+'-receipts')
    must(e==E and book.resolve()==book and s['role']=='peaks','suite')
    job=root/'actor_study.py';original=read(book/'protocol.json')
    must(original['study']==sha(p) and original['launcher']==sha(job),'original controller')
    done=set()
    for i,r in enumerate(s['allocation']):
        k=slug(r['label']);target=book/(k+'.entry.json');out=e/'实验'/k
        if (book/(k+'.verified.json')).exists():
            check=audit(tag,i);query=detail(tag,i)
            must(check==read(book/(k+'.verified.json'))and query==read(book/(k+'.query.json'))and query['passed'],'verified history')
            done.add(i);continue
        must(not out.exists()and not (book/(k+'.json')).exists()and not (book/(k+'.out')).exists(),'actual attempt or partial record')
        if target.exists():
            prior=read(target);digest=sha(target)
            must(target.resolve()==target and prior['permitted'] is False and prior['study']==sha(p)and
                 prior['index']==i and any(not x['valid']for x in prior['windows']),'previous denials only')
            n=len(list(book.glob(k+'.held-*.json')));must(n<5,'review repeated pressure')
            loc=book/(k+'.held-'+str(n)+'.json')
            must(loc.resolve()==loc and not loc.exists(),'retain preflight')
            target.rename(loc)
            must(sha(loc)==digest,'unchanged prior data')
        must(not any((e/'实验'/q['label']).exists()for q in s['allocation'][i+1:]),'order')
        must(len(done)==i,'prefix')
        attempts=sorted(book.glob(k+'.held-*.json'))
        for v in attempts:must(read(v)['permitted']is False and read(v)['study']==sha(p),'prior attempt')
        must(attempts or i>0,'resuming only previously established batch')
        idle(tag,i)
        trace=dict(at=stamp(),task=sha(p),source=sha(job),index=i,earlier=sorted(done),
                   prior={v.name:sha(v)for v in attempts},tool=sha(Path(__file__)))
        save(book/(k+'.attempt-'+str(len(attempts))+'.json'),trace)
        intake=screen(tag,i);save(target,intake)
        if not intake['permitted']:
            print('HELD',i,k,flush=True);return
        print('START',i,k,stamp(),flush=True)
        start=time.perf_counter()
        z=subprocess.run([sys.executable,'-B','-u',str(job),'child',tag,str(i)],
            capture_output=True,cwd=root,creationflags=subprocess.CREATE_NO_WINDOW)
        with (book/(k+'.out')).open('xb')as f:f.write(z.stdout+z.stderr)
        save(book/(k+'.json'),dict(at=stamp(),elapsed=time.perf_counter()-start,code=z.returncode,study=sha(p),
               hashes={u:sha(out/u)for u in ('manifest.json','timing.json','safety.json','preflight.json')if(out/u).exists()}))
        if z.returncode:raise RuntimeError('inspect existing attempt '+k)
        v=audit(tag,i);save(book/(k+'.verified.json'),v)
        q=detail(tag,i,store=True)
        print('PASS',i,k,v['actual'],v['terminal'],round(v['active_hz'],1),q['passed'],flush=True)
        must(q['passed'],'comparison')
        done.add(i)
    review(tag)
if __name__=='__main__':resume(sys.argv[1])
